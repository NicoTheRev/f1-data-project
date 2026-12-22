"""Cliente de la API de OpenF1 y catálogo de los endpoints que ingerimos."""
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


@dataclass(frozen=True)
class Endpoint:
    """
    scope: 'year' se descarga con una petición por temporada;
           'session', con una petición por sesión.
    columns: columnas y tipos que se guardan. Los tipos son explícitos porque los
             inferidos cambian de un archivo a otro y BigQuery no podría leerlos juntos.
    """
    scope: str
    columns: dict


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
    columns = get_endpoint(name).columns
    df = pd.DataFrame(records)
    if df.empty:
        df = pd.DataFrame(columns=list(columns))

    missing = [column for column in columns if column not in df]
    if missing:
        raise ValueError(f'{name}: la API ya no devuelve las columnas {missing}.')
    extra = [column for column in df if column not in columns]
    if extra:
        print(f'{name}: se ignoran columnas que no están en el catálogo: {extra}')

    return df[list(columns)].astype(columns)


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
