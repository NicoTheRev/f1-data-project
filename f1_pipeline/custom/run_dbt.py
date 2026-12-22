from f1_pipeline.utils.dbt import run_dbt

if 'custom' not in globals():
    from mage_ai.data_preparation.decorators import custom


@custom
def build_models(*args, **kwargs):
    """Crea las tablas externas que falten, los modelos de dbt y ejecuta sus tests."""
    run_dbt(
        ['deps'],
        ['run-operation', 'stage_external_sources'],
        ['build'],
    )
