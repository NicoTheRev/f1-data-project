from datetime import datetime, timezone
from pathlib import Path

import pytest
import requests
import yaml

from f1_pipeline.utils import openf1
from f1_pipeline.utils.data_lake import object_key


def reply(status, body, headers=None):
    response = requests.Response()
    response.status_code = status
    response._content = body.encode()
    response.headers.update(headers or {})
    return response


@pytest.fixture
def api(monkeypatch):
    """Sustituye la red por una lista de respuestas y registra las esperas."""
    replies, waits = [], []

    def get(*args, **kwargs):
        item = replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(openf1.requests, 'get', get)
    monkeypatch.setattr(openf1.time, 'sleep', waits.append)
    return replies, waits


def test_reintenta_fallos_transitorios(api):
    replies, waits = api
    replies += [requests.ConnectionError(), reply(500, ''),
                reply(429, '', {'Retry-After': '30'}), reply(200, '[{"a": 1}]')]
    assert openf1.fetch('sessions', year=2026) == [{'a': 1}]
    assert waits == [2, 4, 30]


def test_se_rinde_tras_el_maximo_de_intentos(api):
    replies, waits = api
    replies += [reply(503, '')] * openf1.MAX_ATTEMPTS
    with pytest.raises(RuntimeError, match='HTTP 503'):
        openf1.fetch('sessions', year=2026)
    assert len(waits) == openf1.MAX_ATTEMPTS - 1


def test_404_sin_resultados_es_vacio(api):
    api[0].append(reply(404, '{"detail":"No results found."}'))
    assert openf1.fetch('drivers', session_key=1) == []


@pytest.mark.parametrize('status, body', [(404, '{"detail":"Not Found"}'), (404, '<html>'), (401, '{}')])
def test_otros_errores_de_cliente_no_se_ocultan(api, status, body):
    api[0].append(reply(status, body))
    with pytest.raises(requests.HTTPError):
        openf1.fetch('drivers', session_key=1)


def driver(**changes):
    return {**dict.fromkeys(openf1.ENDPOINTS['drivers'].columns), 'session_key': 1, **changes}


def test_los_tipos_no_dependen_de_los_datos():
    all_null = openf1.to_frame('drivers', [driver()])
    filled = openf1.to_frame('drivers', [driver(driver_number=1, country_code='NED')])
    empty = openf1.to_frame('drivers', [])
    assert dict(all_null.dtypes) == dict(filled.dtypes) == dict(empty.dtypes)


def test_columnas_nuevas_se_ignoran_y_las_ausentes_fallan():
    assert 'nueva' not in openf1.to_frame('drivers', [driver(nueva=1)])
    record = driver()
    del record['team_name']
    with pytest.raises(ValueError, match='team_name'):
        openf1.to_frame('drivers', [record])


def test_solo_sesiones_terminadas_y_no_canceladas():
    def session(key, end, cancelled=False):
        return {'session_key': key, 'date_end': end, 'is_cancelled': cancelled}

    sessions = [
        session(1, '2026-06-01T10:00:00+00:00'),
        session(2, '2026-06-01T10:00:00+00:00', cancelled=True),
        session(3, '2026-06-07T11:00:00+00:00'),  # Terminó hace una hora
        session(4, '2026-06-08T10:00:00+00:00'),
    ]
    now = datetime(2026, 6, 7, 12, tzinfo=timezone.utc)
    assert openf1.finished_session_keys(sessions, now) == [1]


def test_rutas_en_el_bucket():
    # La ruta de sessions es la que ya lee la tabla externa.
    assert object_key('sessions', 2026) == 'raw/sessions/year=2026/f1_sessions.parquet'
    assert object_key('drivers', 2026, 7) == 'raw/drivers/year=2026/session_key=7/f1_drivers.parquet'


def test_endpoint_desconocido():
    with pytest.raises(ValueError, match='Disponibles'):
        openf1.get_endpoint('nada')


def result(**changes):
    return {**dict.fromkeys(openf1.ENDPOINTS['session_result'].columns), 'session_key': 1, **changes}


def test_campos_mixtos_se_guardan_como_texto():
    records = [
        result(position=1, gap_to_leader=0, duration=80.5),
        result(position=None, gap_to_leader='+1 LAP', duration=None),
        result(position='RT', gap_to_leader=[0.1, None], duration=[80.5, None]),
    ]
    df = openf1.to_frame('session_result', records)
    assert df['position'].fillna('nulo').tolist() == ['1', 'nulo', 'RT']
    assert df['gap_to_leader'].tolist() == ['0', '+1 LAP', '[0.1, null]']
    # El exporter vuelve a aplicar los tipos: no debe cambiar nada.
    assert openf1.to_frame('session_result', df).equals(df)


def test_columnas_opcionales_ausentes_quedan_nulas():
    record = result()
    del record['points']
    assert openf1.to_frame('session_result', [record])['points'].isna().all()


def test_las_tablas_externas_coinciden_con_el_catalogo():
    types = {openf1.INT: 'INT64', openf1.FLOAT: 'FLOAT64', openf1.BOOL: 'BOOL',
             openf1.STR: 'STRING', openf1.TEXT: 'STRING'}
    path = Path(__file__).parents[1] / 'f1_dbt/models/staging/src_f1.yml'
    tables = yaml.safe_load(path.read_text())['sources'][0]['tables']
    declared = {t['name']: {c['name']: c['data_type'] for c in t['columns']} for t in tables}
    assert declared == {
        f'ext_{name}': {column: types[dtype] for column, dtype in endpoint.columns.items()}
        for name, endpoint in openf1.ENDPOINTS.items()
    }
