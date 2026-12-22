from datetime import datetime, timezone

from f1_pipeline.utils.ingestion import load, save
from f1_pipeline.utils.openf1 import ENDPOINTS, fetch

if 'custom' not in globals():
    from mage_ai.data_preparation.decorators import custom


@custom
def ingest_all_endpoints(*args, **kwargs):
    """
    Descarga y guarda lo nuevo de todos los endpoints, uno por uno.

    Variables del pipeline: bucket y, opcionalmente, year (por defecto, el año en curso).
    """
    year = int(kwargs.get('year') or datetime.now(timezone.utc).year)
    bucket = kwargs['bucket']

    if not fetch('sessions', year=year):
        print(f'Todavía no hay calendario para {year}.')
        return

    for name in ENDPOINTS:
        save(name, year, bucket, load(name, year, bucket))
