from f1_pipeline.utils.data_lake import stored_session_keys
from f1_pipeline.utils.openf1 import (
    fetch,
    fetch_sessions,
    finished_session_keys,
    get_endpoint,
    to_frame,
)

if 'data_loader' not in globals():
    from mage_ai.data_preparation.decorators import data_loader
if 'test' not in globals():
    from mage_ai.data_preparation.decorators import test


@data_loader
def load_data_from_api(*args, **kwargs):
    """
    Descarga un endpoint de OpenF1 para una temporada.

    Variables del pipeline: endpoint, year, bucket y full_refresh. En los endpoints
    por sesión solo se piden las que faltan en el bucket, salvo con full_refresh.
    """
    name = kwargs['endpoint']
    year = int(kwargs['year'])

    if get_endpoint(name).scope == 'year':
        records = fetch(name, year=year)
        if not records:
            raise ValueError(f'{name}: la API no devolvió datos para {year}.')
        return to_frame(name, records)

    pending = finished_session_keys(fetch('sessions', year=year))
    # Desde la interfaz de Mage la variable puede llegar como texto.
    if str(kwargs.get('full_refresh')).lower() != 'true':
        stored = stored_session_keys(kwargs['bucket'], name, year)
        pending = [key for key in pending if key not in stored]
    print(f'{name} {year}: {len(pending)} sesiones por descargar')
    return to_frame(name, fetch_sessions(name, pending))


@test
def test_output(output, *args) -> None:
    # Puede venir vacío: en los endpoints por sesión significa que no hay nada nuevo.
    assert output is not None, 'El loader no devolvió datos.'
