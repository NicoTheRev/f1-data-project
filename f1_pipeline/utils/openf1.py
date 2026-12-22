"""Cliente de la API de OpenF1 y catálogo de los endpoints que ingerimos."""
import json
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

BASE_URL = 'https://api.openf1.org/v1'
TIMEOUT_SECONDS = 30
MAX_ATTEMPTS = 5
# La API gratuita limita las peticiones por minuto; espaciarlas evita la mayoría de los 429.
SECONDS_BETWEEN_REQUESTS = 2
# Margen tras el final programado para que la sesión haya terminado y sus datos estén completos.
SESSION_SETTLE_TIME = timedelta(hours=6)

# Tipos que admiten nulos: un archivo sin valores en una columna conserva el mismo esquema.
INT, FLOAT, STR, BOOL = 'Int64', 'Float64', 'string', 'boolean'
# Para campos que mezclan números, textos o listas: se guardan como texto (las listas, en JSON).
TEXT = 'text'


@dataclass(frozen=True)
class Endpoint:
    """
    scope: 'year' se descarga con una petición por temporada;
           'session', con una petición por sesión.
    columns: columnas y tipos que se guardan. Los tipos son explícitos porque los
             inferidos cambian de un archivo a otro y BigQuery no podría leerlos juntos.
    optional: columnas que la API omite en algunas sesiones; se guardan como nulas.
    """
    scope: str
    columns: dict
    optional: frozenset = frozenset()


ENDPOINTS = {
    'sessions': Endpoint('year', {
        'session_key': INT,
        'session_type': STR,
        'session_name': STR,
        'date_start': STR,
        'date_end': STR,
        'meeting_key': INT,
        'circuit_key': INT,
        'circuit_short_name': STR,
        'country_key': INT,
        'country_code': STR,
        'country_name': STR,
        'location': STR,
        'gmt_offset': STR,
        'year': INT,
        'is_cancelled': BOOL,
    }),
    'meetings': Endpoint('year', {
        'meeting_key': INT,
        'meeting_name': STR,
        'meeting_official_name': STR,
        'location': STR,
        'country_key': INT,
        'country_code': STR,
        'country_name': STR,
        'country_flag': STR,
        'circuit_key': INT,
        'circuit_short_name': STR,
        'circuit_type': STR,
        'circuit_info_url': STR,
        'circuit_image': STR,
        'gmt_offset': STR,
        'date_start': STR,
        'date_end': STR,
        'year': INT,
        'is_cancelled': BOOL,
    }),
    'drivers': Endpoint('session', {
        'meeting_key': INT,
        'session_key': INT,
        'driver_number': INT,
        'broadcast_name': STR,
        'full_name': STR,
        'name_acronym': STR,
        'team_name': STR,
        'team_colour': STR,
        'first_name': STR,
        'last_name': STR,
        'headshot_url': STR,
        'country_code': STR,
    }),
    'session_result': Endpoint('session', {
        'meeting_key': INT,
        'session_key': INT,
        'driver_number': INT,
        'position': TEXT,
        'number_of_laps': INT,
        'points': FLOAT,
        'dnf': BOOL,
        'dns': BOOL,
        'dsq': BOOL,
        'duration': TEXT,
        'gap_to_leader': TEXT,
    }, optional=frozenset({'points'})),
    'laps': Endpoint('session', {
        'meeting_key': INT,
        'session_key': INT,
        'driver_number': INT,
        'lap_number': INT,
        'date_start': STR,
        'lap_duration': FLOAT,
        'duration_sector_1': FLOAT,
        'duration_sector_2': FLOAT,
        'duration_sector_3': FLOAT,
        'i1_speed': INT,
        'i2_speed': INT,
        'st_speed': INT,
        'is_pit_out_lap': BOOL,
        'segments_sector_1': TEXT,
        'segments_sector_2': TEXT,
        'segments_sector_3': TEXT,
    }),
    'stints': Endpoint('session', {
        'meeting_key': INT,
        'session_key': INT,
        'driver_number': INT,
        'stint_number': INT,
        'lap_start': INT,
        'lap_end': INT,
        'compound': STR,
        'tyre_age_at_start': INT,
    }),
    # pit_duration queda fuera: repite lane_duration.
    'pit': Endpoint('session', {
        'meeting_key': INT,
        'session_key': INT,
        'driver_number': INT,
        'lap_number': INT,
        'date': STR,
        'lane_duration': FLOAT,
        'stop_duration': FLOAT,
    }),
    'weather': Endpoint('session', {
        'meeting_key': INT,
        'session_key': INT,
        'date': STR,
        'air_temperature': FLOAT,
        'track_temperature': FLOAT,
        'humidity': FLOAT,
        'pressure': FLOAT,
        'rainfall': INT,
        'wind_direction': INT,
        'wind_speed': FLOAT,
    }),
}


def get_endpoint(name):
    if name not in ENDPOINTS:
        raise ValueError(f"Endpoint desconocido: '{name}'. Disponibles: {', '.join(ENDPOINTS)}")
    return ENDPOINTS[name]


def fetch(name, **params):
    """Devuelve los registros de un endpoint. Reintenta los fallos transitorios."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        wait = 2 ** attempt
        try:
            response = requests.get(f'{BASE_URL}/{name}', params=params, timeout=TIMEOUT_SECONDS)
        except (requests.ConnectionError, requests.Timeout) as error:
            problem = repr(error)
        else:
            if response.status_code == 404 and _is_no_results(response):
                return []
            if response.status_code != 429 and response.status_code < 500:
                response.raise_for_status()
                return response.json()
            problem = f'HTTP {response.status_code}'
            retry_after = response.headers.get('Retry-After', '')
            if retry_after.isdigit():
                wait = max(wait, int(retry_after))

        if attempt < MAX_ATTEMPTS:
            print(f'{name} {params}: {problem}. Reintento {attempt} en {wait} s.')
            time.sleep(wait)

    raise RuntimeError(f'{name} {params}: sin respuesta tras {MAX_ATTEMPTS} intentos ({problem}).')


def _is_no_results(response):
    """OpenF1 responde 404 tanto si no hay datos como si la ruta no existe."""
    try:
        return response.json().get('detail') == 'No results found.'
    except ValueError:
        return False


def to_frame(name, records):
    """Convierte los registros en un DataFrame con las columnas y tipos del catálogo."""
    endpoint = get_endpoint(name)
    columns = endpoint.columns
    # Sin inferir tipos: pandas convertiría en decimales los enteros con nulos.
    df = pd.DataFrame(records, dtype=object)
    if df.empty:
        df = pd.DataFrame(columns=list(columns), dtype=object)

    missing = [column for column in columns if column not in df]
    required = [column for column in missing if column not in endpoint.optional]
    if required:
        raise ValueError(f'{name}: la API ya no devuelve las columnas {required}.')
    for column in missing:
        df[column] = None
    extra = [column for column in df if column not in columns]
    if extra:
        print(f'{name}: se ignoran columnas que no están en el catálogo: {extra}')

    df = df[list(columns)]
    for column, dtype in columns.items():
        if dtype == TEXT:
            df[column] = df[column].map(_to_text)
    return df.astype({column: STR if dtype == TEXT else dtype for column, dtype in columns.items()})


def _to_text(value):
    if isinstance(value, str):
        return value
    if not isinstance(value, list) and pd.isna(value):
        return None
    return json.dumps(value)


def finished_session_keys(sessions, now=None):
    """Claves de las sesiones no canceladas que ya terminaron."""
    limit = (now or datetime.now(timezone.utc)) - SESSION_SETTLE_TIME
    return [
        session['session_key']
        for session in sessions
        if not session['is_cancelled'] and datetime.fromisoformat(session['date_end']) < limit
    ]


def fetch_sessions(name, session_keys):
    """Descarga un endpoint sesión por sesión y devuelve todos los registros."""
    records = []
    for position, session_key in enumerate(session_keys, start=1):
        if position > 1:
            time.sleep(SECONDS_BETWEEN_REQUESTS)
        rows = fetch(name, session_key=session_key)
        print(f'[{position}/{len(session_keys)}] {name} sesión {session_key}: {len(rows)} registros')
        records.extend(rows)
    return records
