"""
Almacén de prueba: los modelos de dbt ejecutados sin conexión a BigQuery.

dbt compila el SQL, sqlglot lo traduce a DuckDB y se ejecuta sobre unos pocos registros
que pasan por el mismo código de tipos que la ingesta.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest
import sqlglot
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from f1_pipeline.utils.openf1 import ENDPOINTS, to_frame

ROOT = Path(__file__).parents[1]
DBT = Path(sys.executable).with_name('dbt')

QUALIFYING, RACE = 1, 2


def row(endpoint, **values):
    return {**dict.fromkeys(ENDPOINTS[endpoint].columns), **values}


def session(key, name, start, end):
    return row('sessions', session_key=key, meeting_key=10, circuit_key=20, year=2026, session_name=name,
               session_type=name, date_start=start, date_end=end, is_cancelled=False,
               circuit_short_name='Test', country_name='Test')


def driver(session_key, number, name, team):
    return row('drivers', session_key=session_key, driver_number=number, full_name=name,
               name_acronym=name[-3:], team_name=team, team_colour='4781D7')


def result(session_key, number, **values):
    return row('session_result', session_key=session_key, driver_number=number,
               **{'dnf': False, 'dns': False, 'dsq': False, **values})


def lap(number, out=False):
    return row('laps', session_key=RACE, driver_number=36, lap_number=number, is_pit_out_lap=out)


def stint(number, first, last, compound, age):
    return row('stints', session_key=RACE, driver_number=36, stint_number=number,
               lap_start=first, lap_end=last, compound=compound, tyre_age_at_start=age)


def weather(track, rain):
    return row('weather', session_key=RACE, date=f'2026-03-08T04:0{rain}:00+00:00',
               track_temperature=track, rainfall=rain)


RECORDS = {
    'meetings': [row('meetings', meeting_key=10, circuit_key=20, year=2026, is_cancelled=False,
                     meeting_name='Test Grand Prix',
                     date_start='2026-03-06T00:00:00+00:00', date_end='2026-03-08T06:00:00+00:00')],
    'sessions': [
        session(QUALIFYING, 'Qualifying', '2026-03-07T05:00:00+00:00', '2026-03-07T06:00:00+00:00'),
        session(RACE, 'Race', '2026-03-08T04:00:00+00:00', '2026-03-08T06:00:00+00:00'),
    ],
    # El mismo piloto cambia de número y de equipo entre sesiones
    'drivers': [
        driver(QUALIFYING, 90, 'Ayumu IWASA', 'Racing Bulls'),
        driver(RACE, 36, 'Ayumu IWASA', 'Red Bull Racing'),
        driver(RACE, 1, 'Lando NORRIS', 'McLaren'),
    ],
    'session_result': [
        result(QUALIFYING, 90, position='RT', duration=[80.5, 79.9, None], gap_to_leader=[0, 0.2, None]),
        result(RACE, 1, position=1, points=25.0, duration=5400.5, gap_to_leader=0),
        result(RACE, 36, position=2, points=18.0, gap_to_leader='+2 LAPS'),
    ],
    'laps': [lap(1), lap(2), lap(3, out=True), lap(4)],
    # Los dos primeros stints se solapan en la vuelta 2, y la vuelta 4 no tiene stint
    'stints': [stint(1, 1, 2, 'SOFT', 3), stint(2, 2, 3, 'UNKNOWN', 0)],
    # El 99 no está inscrito en la sesión
    'pit': [row('pit', session_key=RACE, driver_number=number, lap_number=2) for number in (36, 99)],
    'weather': [weather(30.0, 1), weather(30.0, 1), weather(0.0, 0)],
}


@pytest.fixture(scope='session')
def warehouse(tmp_path_factory):
    directory = tmp_path_factory.mktemp('dbt')
    manifest = compile_project(directory)

    connection = duckdb.connect()
    connection.execute("set timezone = 'UTC'; create schema f1_raw; create schema f1_analytics")
    for name in ENDPOINTS:
        path = directory / f'{name}.parquet'
        to_frame(name, RECORDS[name]).to_parquet(path, index=False)
        connection.execute(f"create table f1_raw.ext_{name} as select * from '{path}'")

    nodes = manifest['nodes'].values()
    pending = [node for node in nodes if node['resource_type'] == 'model']
    built = set(manifest['sources'])
    while pending:
        node = next(node for node in pending if built.issuperset(node['depends_on']['nodes']))
        connection.execute(f"create table f1_analytics.{node['name']} as {to_duckdb(node)}")
        built.add(node['unique_id'])
        pending.remove(node)

    connection.execute('use f1_analytics')
    return connection, {node['name']: to_duckdb(node) for node in nodes if node['resource_type'] == 'test'}


def compile_project(directory):
    """Compila el proyecto con una llave falsa: compilar no se conecta a BigQuery."""
    project = directory / 'f1_dbt'
    shutil.copytree(ROOT / 'f1_dbt', project, ignore=shutil.ignore_patterns('target', 'dbt_packages', 'logs'))
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    credentials = directory / 'gcp_credentials' / 'mage-service-account.json'
    credentials.parent.mkdir()
    credentials.write_text(json.dumps({
        'type': 'service_account', 'project_id': 'test', 'private_key': key.decode(),
        'client_email': 'test@test.iam.gserviceaccount.com', 'token_uri': 'http://127.0.0.1:1/token',
    }))
    for command in (['deps'], ['compile', '--no-populate-cache', '--no-introspect']):
        run = subprocess.run([DBT, *command, '--profiles-dir', '.'], cwd=project, capture_output=True, text=True,
                             env={**os.environ, 'DBT_SEND_ANONYMOUS_USAGE_STATS': 'false'})
        assert run.returncode == 0, run.stdout + run.stderr
    return json.loads((project / 'target' / 'manifest.json').read_text())


def to_duckdb(node):
    sql = node['compiled_code'].replace(f"`{node['database']}`.", '')
    return sqlglot.transpile(sql, read='bigquery', write='duckdb')[0]
