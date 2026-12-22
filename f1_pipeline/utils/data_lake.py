"""Lectura y escritura de la capa raw en Google Cloud Storage."""
import io
import re

from google.cloud import storage

# Un archivo por temporada, o por sesión, de modo que repetir una carga lo reemplaza:
#   raw/{endpoint}/year={year}/f1_{endpoint}.parquet
#   raw/{endpoint}/year={year}/session_key={session_key}/f1_{endpoint}.parquet


def object_key(endpoint, year, session_key=None):
    session = '' if session_key is None else f'session_key={session_key}/'
    return f'raw/{endpoint}/year={year}/{session}f1_{endpoint}.parquet'


def stored_session_keys(bucket_name, endpoint, year):
    """Claves de las sesiones que ya tienen archivo en el bucket."""
    blobs = storage.Client().list_blobs(bucket_name, prefix=f'raw/{endpoint}/year={year}/')
    matches = (re.search(r'/session_key=(\d+)/', blob.name) for blob in blobs)
    return {int(match.group(1)) for match in matches if match}


def write_parquet(bucket_name, key, df):
    buffer = io.BytesIO()
    df.to_parquet(buffer, index=False, engine='pyarrow')
    buffer.seek(0)
    blob = storage.Client().bucket(bucket_name).blob(key)
    blob.upload_from_file(buffer, content_type='application/octet-stream')
    print(f'gs://{bucket_name}/{key}: {len(df)} registros')
