"""Pasos de la ingesta de un endpoint, compartidos por los pipelines."""
from f1_pipeline.utils.data_lake import object_key, stored_session_keys, write_parquet
from f1_pipeline.utils.openf1 import (
    fetch,
    fetch_sessions,
    finished_session_keys,
    get_endpoint,
    to_frame,
)


def load(name, year, bucket, full_refresh=False):
    """
    Descarga un endpoint para una temporada.

    En los endpoints por sesión solo pide las que faltan en el bucket, salvo con
    full_refresh, y puede devolver un DataFrame vacío si no hay nada nuevo.
    """
    if get_endpoint(name).scope == 'year':
        records = fetch(name, year=year)
        if not records:
            raise ValueError(f'{name}: la API no devolvió datos para {year}.')
        return to_frame(name, records)

    pending = finished_session_keys(fetch('sessions', year=year))
    if not full_refresh:
        stored = stored_session_keys(bucket, name, year)
        pending = [key for key in pending if key not in stored]
    print(f'{name} {year}: {len(pending)} sesiones por descargar')
    return to_frame(name, fetch_sessions(name, pending))


def save(name, year, bucket, df):
    """Guarda los datos en GCS como Parquet: un archivo por temporada o por sesión."""
    # Mage puede alterar los tipos al pasar datos entre bloques; se vuelven a fijar.
    df = to_frame(name, df)

    if df.empty:
        print(f'{name} {year}: no hay datos nuevos que guardar.')
    elif get_endpoint(name).scope == 'year':
        write_parquet(bucket, object_key(name, year), df)
    else:
        for session_key, rows in df.groupby('session_key'):
            write_parquet(bucket, object_key(name, year, session_key), rows)
