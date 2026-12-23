import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import sqlglot
from google.api_core.exceptions import Forbidden
from google.auth.exceptions import DefaultCredentialsError
from streamlit.testing.v1 import AppTest

DASHBOARD = Path(__file__).parents[1] / 'dashboard'
sys.path.insert(0, str(DASHBOARD))

import data  # noqa: E402
import metrics  # noqa: E402
import style  # noqa: E402


def race_laps(wear, fuel=-0.05, stops=(15, 20, 25, 30)):
    """Carrera de 50 vueltas con desgaste y efecto del combustible conocidos."""
    rows = []
    for index, stop in enumerate(stops):
        for lap in range(1, 51):
            compound, age = ('SOFT', lap - 1) if lap <= stop else ('HARD', lap - stop - 1)
            rows.append({
                'full_name': f'Piloto {index}', 'lap_number': lap,
                'lap_seconds': 90 + index * 0.2 + fuel * lap + wear.get(compound, 0) * age,
                'is_pit_in_lap': lap == stop, 'is_pit_out_lap': lap == stop + 1,
                'stint_number': 1 if lap <= stop else 2, 'tyre_compound': compound, 'tyre_age_laps': age,
            })
    return pd.DataFrame(rows)


def test_la_degradacion_se_separa_del_combustible():
    summary, curve = metrics.tyre_degradation(race_laps({'SOFT': 0.10, 'HARD': 0.03}))
    assert summary['tyre_compound'].tolist() == ['SOFT', 'HARD']
    assert summary['seconds_per_lap'].tolist() == pytest.approx([0.10, 0.03], abs=1e-6)
    hard = curve[curve['tyre_compound'] == 'HARD']
    assert hard['seconds_lost'].to_numpy() == pytest.approx(0.03 * hard['tyre_age_laps'].to_numpy(), abs=1e-6)


def test_degradacion_no_se_estima_sin_datos_fiables():
    wear = {'SOFT': 0.10, 'HARD': 0.03}
    wet = race_laps(wear).replace({'tyre_compound': {'HARD': 'INTERMEDIATE'}})
    # Sin paradas, la edad del neumático y la vuelta son lo mismo
    no_stops = race_laps(wear, stops=(50, 50, 50))
    noisy = race_laps(wear)
    noisy['lap_seconds'] += np.random.default_rng(0).normal(0, 1.5, len(noisy))
    for laps in (wet, no_stops, noisy, race_laps(wear).head(20), race_laps(wear).head(0)):
        summary, curve = metrics.tyre_degradation(laps)
        assert summary.empty and curve.empty


def test_vueltas_representativas():
    laps = race_laps({}, stops=(15,))
    laps.loc[laps['lap_number'] == 40, 'lap_seconds'] = 130  # Coche de seguridad
    clean = metrics.representative_laps(laps)
    assert set(laps['lap_number']) - set(clean['lap_number']) == {1, 15, 16, 40}
    assert clean.groupby('segment')['lap_number'].agg(['min', 'max']).to_numpy().tolist() == [[2, 14], [17, 39], [41, 50]]


def test_puntos_acumulados_incluye_eventos_sin_puntuar():
    points = pd.DataFrame(
        [('A', 1, 'Uno', 25), ('A', 2, 'Uno', 25), ('B', 1, 'Dos', 18), ('C', 3, 'Dos', 25)],
        columns=['full_name', 'day', 'team_name', 'points'])
    points['meeting_started_at'] = pd.to_datetime('2026-01-01') + pd.to_timedelta(points['day'], unit='D')
    points['meeting_name'] = 'GP ' + points['day'].astype(str)
    cumulative = metrics.cumulative_points(points, 'full_name')
    by_driver = cumulative.sort_values('round').groupby('full_name')['points'].apply(list).to_dict()
    assert by_driver == {'A': [25, 50, 50], 'B': [18, 18, 18], 'C': [0, 0, 25]}
    teams = metrics.standings(metrics.cumulative_points(points, 'team_name'), 'team_name')
    assert teams.to_numpy().tolist() == [[1, 'Uno', 50], [2, 'Dos', 43]]


def test_diferencia_con_la_pole_y_posiciones_ganadas():
    qualifying = pd.DataFrame({
        'full_name': ['A', 'B', 'C'], 'finishing_position': [1, 2, 3],
        'q1_seconds': [81.0, 80.9, 81.5], 'q2_seconds': [80.5, 80.4, None], 'q3_seconds': [80.0, None, None]})
    race = pd.DataFrame({'full_name': ['C', 'A', 'B'], 'finishing_position': [1, 2, None]})
    table = metrics.qualifying_table(qualifying, race)
    assert table['gap_to_pole'].tolist() == pytest.approx([0, 0.4, 1.5])
    assert table['positions_gained'].fillna(-99).tolist() == [-1, -99, 2]


def test_clasificacion_con_un_piloto_sin_posicion():
    # BigQuery devuelve pd.NA, que no se puede usar en una condición
    qualifying = pd.DataFrame({
        'full_name': ['A', 'B'], 'team_name': ['X', 'Y'],
        'finishing_position': pd.array([1, None], dtype='Int64'),
        'q1_seconds': [81.0, 82.0], 'q2_seconds': [80.5, None], 'q3_seconds': [80.0, None]})
    race = pd.DataFrame({'full_name': ['A', 'B'], 'finishing_position': pd.array([1, 2], dtype='Int64')})
    html = style.qualifying_tower(metrics.qualifying_table(qualifying, race), {}, 'Carrera')
    assert 'Pole' in html
    assert '+2.000' in html


def test_ranking_de_paradas_sin_banderas_rojas():
    # El pit lane de la sesión 2 es 10 s más largo; una parada incluye una bandera roja
    rows = [(session, team, 20 + 10 * (session == 2) + extra, 2 + extra)
            for session in (1, 2) for team, extra in (('Rápido', 0), ('Medio', 0.5), ('Lento', 1)) for _ in range(3)]
    stops = pd.DataFrame(rows + [(1, 'Rápido', 1800, 900)],
                         columns=['session_id', 'team_name', 'pit_lane_seconds', 'stationary_seconds'])
    ranking = metrics.pit_stop_ranking(stops, 'team_name')
    assert ranking[['team_name', 'median', 'lane_delta', 'stops']].to_numpy().tolist() == [
        ['Rápido', 2.0, -0.5, 6], ['Medio', 2.5, 0.0, 6], ['Lento', 3.0, 0.5, 6]]


def test_cara_a_cara():
    def result(day, name, position, q2, q3):
        return {'session_id': day, 'session_name': 'Qualifying', 'meeting_name': f'GP {day}', 'meeting_started_at': day,
                'full_name': name, 'finishing_position': position, 'q1_seconds': 82.0, 'q2_seconds': q2, 'q3_seconds': q3}

    results = pd.DataFrame([
        result(1, 'A', 1, 81.0, 80.0), result(1, 'B', 2, 81.5, 80.3),
        result(2, 'A', 9, 81.2, 80.8), result(2, 'B', 12, 81.0, None),  # Solo coincidieron hasta Q2
        result(3, 'A', None, None, None), result(3, 'B', 5, 81.0, 80.0),  # A no se clasificó
        result(4, 'B', 1, 81.0, 80.0),
    ])
    duel = metrics.qualifying_duel(results, 'A', 'B')
    assert duel['delta'].tolist() == pytest.approx([-0.3, 0.2, 0.0])
    assert metrics.wins(duel) == (2, 0)


def test_formato_de_tiempos_y_colores():
    assert [style.lap_time(value) for value in (83.956, 59.9996, 119.9999, None)] == [
        '1:23.956', '1:00.000', '2:00.000', '']
    assert style.readable('F47600') == '#f47600'
    assert style.readable('00102A') != '#00102a'  # Demasiado oscuro para el fondo
    assert style.readable(None) == style.UNKNOWN_TEAM


@pytest.mark.parametrize('error', [Forbidden('detalle interno'), DefaultCredentialsError('detalle interno')])
def test_un_fallo_de_bigquery_no_muestra_detalles(monkeypatch, error):
    def fail():
        raise error

    monkeypatch.setattr(data, '_client', fail)
    app = AppTest.from_file(str(DASHBOARD / 'app.py'), default_timeout=30).run()
    assert not app.exception
    assert [message.value for message in app.error] == [
        'No se pudieron cargar los datos. Inténtalo de nuevo más tarde.']


def test_la_llave_sale_de_los_secretos_si_existen(monkeypatch):
    clients = []
    monkeypatch.setattr(data.bigquery, 'Client', lambda **options: clients.append(options))
    monkeypatch.setattr(data.service_account.Credentials, 'from_service_account_info', lambda info: info)
    for secrets in ({'gcp_service_account': {'client_email': 'a@b'}}, {}):
        monkeypatch.setattr(data.st, 'secrets', secrets)
        data._client.__wrapped__()
    project = data.DATASET.split('.')[0]
    assert clients == [{'project': project, 'credentials': {'client_email': 'a@b'}}, {'project': project}]


def test_la_app_funciona_sobre_los_modelos_de_dbt(warehouse, monkeypatch):
    connection = warehouse[0]

    def run_query(sql, **params):
        return connection.execute(sqlglot.transpile(sql, read='bigquery', write='duckdb')[0], params or None).df()

    monkeypatch.setattr(data, 'run_query', run_query)
    app = AppTest.from_file(str(DASHBOARD / 'app.py'), default_timeout=30).run()
    assert not app.exception

    def tower():
        html = next(block.proto.body for block in app.get('html') if '<table' in block.proto.body)
        cells = [re.findall(r'<td[^>]*>(.*?)</td>', row) for row in re.findall(r'<tr>(.*?)</tr>', html)[1:]]
        return [[re.sub('<[^>]+>', '', cell) for cell in row] for row in cells]

    assert [row[:5] for row in tower()] == [
        ['1', 'Lando NORRIS', 'McLaren', 'Ganador', '25'],
        ['2', 'Ayumu IWASA', 'Red Bull Racing', '+2 vueltas', '18']]
    assert next(t.value for t in app.dataframe if 'position' in t.value)['points'].tolist() == [25, 18]

    assert 'hasta el 8 de marzo de 2026' in app.caption[-1].value

    session = next(control for control in app.segmented_control if control.label == 'Sesión')
    session.set_value('Qualifying').run()
    assert not app.exception
    assert tower() == [['', 'Ayumu IWASA', 'Racing Bulls', '1:20.500', '1:19.900', '', '', '2', 'Sin clasificar']]
