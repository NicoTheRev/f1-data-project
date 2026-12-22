# F1 Data Project

Pipeline de datos de Fórmula 1 a partir de la API pública [OpenF1](https://openf1.org).

```
OpenF1 API ──> Mage ──> GCS (Parquet) ──> BigQuery (tabla externa) ──> dbt (staging y marts)
```

Por ahora cubre las sesiones de la temporada 2026.

## Estructura

| Ruta | Contenido |
|---|---|
| `docker-compose.yml` | Servicio de Mage |
| `f1_pipeline/` | Proyecto de Mage; el pipeline es `f1_api_to_gcs` |
| `f1_dbt/` | Proyecto de dbt |

## Requisitos

- Docker con Compose, y Python 3.12 para dbt.
- Un proyecto de GCP con un bucket y BigQuery.
- Una cuenta de servicio con permiso para escribir en el bucket, leerlo, y ejecutar consultas y crear tablas en BigQuery.

Guarda la llave en `gcp_credentials/mage-service-account.json` (ignorada por git).

Para usar tu propio GCP, cambia estos valores:

| Valor | Archivo |
|---|---|
| Bucket (`f1-data-lake-raw`) | `f1_pipeline/data_exporters/export_f1_to_gcs.py` |
| Proyecto y región | `f1_dbt/profiles.yml` |
| Proyecto de la fuente | `f1_dbt/models/staging/src_f1.yml` |

## Ejecución

### 1. Ingesta con Mage

```bash
docker compose up -d
```

Abre <http://localhost:6789> y ejecuta el pipeline `f1_api_to_gcs`. Escribe
`gs://f1-data-lake-raw/raw/sessions/year=2026/f1_sessions.parquet`.

> Mage arranca sin autenticación: no expongas el puerto 6789 fuera de tu equipo.

### 2. Tabla externa (solo la primera vez)

Los datasets deben estar en una región compatible con la del bucket (el perfil usa `us-central1`).

```sql
create schema if not exists `f1-telemetry-pipeline-499103.f1_raw`
options (location = 'us-central1');

create external table if not exists `f1-telemetry-pipeline-499103.f1_raw.ext_sessions`
options (
  format = 'PARQUET',
  uris = ['gs://f1-data-lake-raw/raw/sessions/*']
);
```

### 3. Transformación con dbt

```bash
python3.12 -m venv dbt-env
source dbt-env/bin/activate
pip install -r f1_dbt/requirements.txt
cd f1_dbt
dbt build --profiles-dir .
```

`dbt build` crea los modelos y ejecuta los tests.

## Modelos

| Modelo | Tipo | Contenido |
|---|---|---|
| `stg_sessions` | Vista | Sesiones con tipos y nombres estandarizados |
| `dim_circuits` | Tabla | Un registro por circuito |
| `fact_sessions` | Tabla | Un registro por sesión programada |

`fact_sessions` conserva las sesiones canceladas. Para excluirlas:

```sql
select * from f1_analytics.fact_sessions where not is_cancelled
```
