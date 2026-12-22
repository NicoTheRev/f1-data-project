from pandas import DataFrame

from f1_pipeline.utils.ingestion import save

if 'data_exporter' not in globals():
    from mage_ai.data_preparation.decorators import data_exporter


@data_exporter
def export_data_to_google_cloud_storage(df: DataFrame, **kwargs) -> None:
    """
    Guarda los datos en GCS.

    Usa el cliente nativo de Google, que toma las credenciales de
    GOOGLE_APPLICATION_CREDENTIALS, en lugar de io_config.yaml.
    """
    save(kwargs['endpoint'], int(kwargs['year']), kwargs['bucket'], df)
