import pytest

from f1_pipeline.utils import ingestion


@pytest.fixture
def lake(monkeypatch):
    """Sustituye la API y el bucket: las sesiones 1 a 3 terminaron y la 1 ya está guardada."""
    sessions = [{'session_key': key, 'date_end': '2026-03-08T06:00:00+00:00', 'is_cancelled': False}
                for key in (1, 2, 3)]
    row = dict.fromkeys(ingestion.get_endpoint('pit').columns)
    written = {}
    monkeypatch.setattr(ingestion, 'fetch', lambda name, **params: sessions)
    monkeypatch.setattr(ingestion, 'fetch_sessions',
                        lambda name, keys: [{**row, 'session_key': key} for key in keys])
    monkeypatch.setattr(ingestion, 'stored_session_keys', lambda *args: {1})
    monkeypatch.setattr(ingestion, 'write_parquet', lambda bucket, key, df: written.update({key: len(df)}))
    return written


@pytest.mark.parametrize('full_refresh, expected', [(False, [2, 3]), (True, [1, 2, 3])])
def test_solo_descarga_lo_que_falta(lake, full_refresh, expected):
    df = ingestion.load('pit', 2026, 'bucket', full_refresh)
    ingestion.save('pit', 2026, 'bucket', df)
    assert lake == {f'raw/pit/year=2026/session_key={key}/f1_pit.parquet': 1 for key in expected}


def test_sin_novedades_no_escribe(lake, monkeypatch):
    monkeypatch.setattr(ingestion, 'stored_session_keys', lambda *args: {1, 2, 3})
    ingestion.save('pit', 2026, 'bucket', ingestion.load('pit', 2026, 'bucket'))
    assert lake == {}
