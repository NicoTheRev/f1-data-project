import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import sqlglot
from streamlit.testing.v1 import AppTest

DASHBOARD = Path(__file__).parents[1] / 'dashboard'
sys.path.insert(0, str(DASHBOARD))

import data  # noqa: E402
import metrics  # noqa: E402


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


def test_la_app_funciona_sobre_los_modelos_de_dbt(warehouse, monkeypatch):
    connection = warehouse[0]

    def run_query(sql, **params):
        return connection.execute(sqlglot.transpile(sql, read='bigquery', write='duckdb')[0], params or None).df()

    monkeypatch.setattr(data, 'run_query', run_query)
    app = AppTest.from_file(str(DASHBOARD / 'app.py'), default_timeout=30).run()
    assert not app.exception
    result, standings = (table.value for table in app.dataframe)
    assert result['full_name'].tolist() == ['Lando NORRIS', 'Ayumu IWASA']
    assert result['result'].tolist() == ['Ganador', '+2 vueltas']
    assert standings['points'].tolist() == [25, 18]
