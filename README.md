# F1 Data Project

Pipeline de datos de Fórmula 1 a partir de la API pública [OpenF1](https://openf1.org).

```
OpenF1 API ──> Mage ──> GCS (Parquet) ──> BigQuery (tabla externa) ──> dbt (staging y marts)
```

Cubre sesiones, eventos, pilotos, resultados, vueltas, neumáticos, paradas y clima de la temporada 2026.

## Estructura

| Ruta | Contenido |
|---|---|
| `docker-compose.yml` | Servicio de Mage |
| `f1_pipeline/` | Proyecto de Mage; el pipeline es `f1_api_to_gcs` |
| `f1_dbt/` | Proyecto de dbt |
| `tests/` | Tests del código de ingesta |

## Requisitos

- Docker con Compose, y Python 3.12 para dbt.
- Un proyecto de GCP con un bucket y BigQuery.
- Una cuenta de servicio con permiso para escribir en el bucket, leerlo, y ejecutar consultas y crear tablas en BigQuery.

Guarda la llave en `gcp_credentials/mage-service-account.json` (ignorada por git).

Para usar tu propio GCP, cambia estos valores:

| Valor | Archivo |
|---|---|
| Bucket (`f1-data-lake-raw`) | `f1_pipeline/pipelines/f1_api_to_gcs/metadata.yaml` y `f1_dbt/models/staging/src_f1.yml` |
| Proyecto y región | `f1_dbt/profiles.yml` |
| Proyecto de la fuente | `f1_dbt/models/staging/src_f1.yml` |

## Ejecución

### 1. Ingesta con Mage

```bash
docker compose up -d
```

Abre <http://localhost:6789> y ejecuta el pipeline `f1_api_to_gcs`. Se configura con sus variables:

| Variable | Valor inicial | Uso |
|---|---|---|
| `endpoint` | `sessions` | Qué descargar (ver abajo) |
| `year` | `2026` | Temporada |
| `bucket` | `f1-data-lake-raw` | Bucket de destino |
| `full_refresh` | `false` | Con `true`, vuelve a descargar las sesiones ya guardadas |

También se puede ejecutar desde la terminal:

```bash
docker compose exec mage mage run f1_pipeline f1_api_to_gcs --runtime-vars '{"endpoint": "drivers", "year": 2026}'
```

- `sessions` y `meetings` se guardan en un archivo por temporada, que cada ejecución reemplaza.
- `drivers`, `session_result`, `laps`, `stints`, `pit` y `weather` se guardan en un archivo por sesión
  y solo descargan las sesiones terminadas que faltan. La primera carga de una temporada tarda unos
  5 minutos por endpoint, por el límite de peticiones de la API.

Los modelos de dbt necesitan los ocho. Para cargarlos todos:

```bash
for endpoint in sessions meetings drivers session_result laps stints pit weather; do
  docker compose exec -T mage mage run f1_pipeline f1_api_to_gcs --runtime-vars "{\"endpoint\": \"$endpoint\"}" || break
done
```

> Mage arranca sin autenticación: no expongas el puerto 6789 fuera de tu equipo.

### 2. Transformación con dbt

```bash
python3.12 -m venv dbt-env
source dbt-env/bin/activate
pip install -r f1_dbt/requirements.txt
cd f1_dbt
dbt deps --profiles-dir .
```

Con los ocho endpoints ya cargados, crea las tablas externas de BigQuery que faltan (la definición está en `models/staging/src_f1.yml`):

```bash
dbt run-operation stage_external_sources --profiles-dir .
```

Las que ya existen no se tocan. Para reemplazarlas tras cambiar su definición, añade
`--vars 'ext_full_refresh: true'`; no afecta a los archivos del bucket.

Crea los modelos y ejecuta los tests:

```bash
dbt build --profiles-dir .
```

## Añadir un endpoint

1. Regístralo en `ENDPOINTS` (`f1_pipeline/utils/openf1.py`) con su alcance (`year` o `session`), columnas y tipos.
2. Ejecuta el pipeline con ese `endpoint`.
3. Declara su tabla externa en `f1_dbt/models/staging/src_f1.yml` y crea sus modelos.

## Tests de la ingesta

```bash
pip install pytest pandas pyarrow requests google-cloud-storage pyyaml
python -m pytest tests
```

## Modelos

La capa staging (`stg_*`, vistas) estandariza nombres y tipos. Los marts (tablas) son:

| Modelo | Un registro por |
|---|---|
| `dim_meetings` | Evento (gran premio o test) |
| `dim_circuits` | Circuito |
| `dim_drivers` | Piloto |
| `fact_sessions` | Sesión programada |
| `fact_results` | Piloto y sesión |
| `fact_laps` | Vuelta de cada piloto, con su neumático |
| `fact_pit_stops` | Paso por el pit lane |
| `fact_session_weather` | Sesión, con el resumen del clima |

A tener en cuenta:

- `fact_sessions` conserva las sesiones canceladas; para excluirlas, filtra con `not is_cancelled`.
- El equipo de un piloto puede cambiar en la temporada: usa el `team_name` de los hechos.
- `lap_number` en `fact_pit_stops` es la vuelta de entrada en carrera y la de salida en las demás sesiones.

Ejemplo: ritmo medio por compuesto en carrera.

```sql
select
    laps.tyre_compound,
    count(*) as laps,
    avg(laps.lap_seconds) as avg_lap_seconds
from f1_analytics.fact_laps as laps
inner join f1_analytics.fact_sessions as sessions using (session_id)
where sessions.session_name = 'Race'
    and not laps.is_pit_in_lap
    and not laps.is_pit_out_lap
group by laps.tyre_compound
```
