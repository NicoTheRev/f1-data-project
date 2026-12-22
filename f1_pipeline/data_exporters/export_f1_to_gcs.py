from pandas import DataFrame

from f1_pipeline.utils.data_lake import object_key, write_parquet
from f1_pipeline.utils.openf1 import get_endpoint, to_frame

if 'data_exporter' not in globals():
    from mage_ai.data_preparation.decorators import data_exporter


@data_exporter
def export_data_to_google_cloud_storage(df: DataFrame, **kwargs) -> None:
    """
    Guarda los datos en GCS como Parquet: un archivo por temporada o por sesión.

    Usa el cliente nativo de Google, que toma las credenciales de
    GOOGLE_APPLICATION_CREDENTIALS, en lugar de io_config.yaml.
    """
    name = kwargs['endpoint']
    year = int(kwargs['year'])
    bucket = kwargs['bucket']

    # Mage puede alterar los tipos al pasar datos entre bloques; se vuelven a fijar.
    df = to_frame(name, df)

    if df.empty:
        print(f'{name} {year}: no hay datos nuevos que guardar.')
    elif get_endpoint(name).scope == 'year':
        write_parquet(bucket, object_key(name, year), df)
    else:
        for session_key, rows in df.groupby('session_key'):
            write_parquet(bucket, object_key(name, year, session_key), rows)
