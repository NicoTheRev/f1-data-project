from f1_pipeline.utils.ingestion import load

if 'data_loader' not in globals():
    from mage_ai.data_preparation.decorators import data_loader
if 'test' not in globals():
    from mage_ai.data_preparation.decorators import test


@data_loader
def load_data_from_api(*args, **kwargs):
    """
    Descarga un endpoint de OpenF1 para una temporada.

    Variables del pipeline: endpoint, year, bucket y full_refresh.
    """
    # Desde la interfaz de Mage la variable puede llegar como texto.
    full_refresh = str(kwargs.get('full_refresh')).lower() == 'true'
    return load(kwargs['endpoint'], int(kwargs['year']), kwargs['bucket'], full_refresh)


@test
def test_output(output, *args) -> None:
    # Puede venir vacío: en los endpoints por sesión significa que no hay nada nuevo.
    assert output is not None, 'El loader no devolvió datos.'
