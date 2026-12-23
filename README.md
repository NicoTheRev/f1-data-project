# F1 Data Project

[![CI](https://github.com/NicoTheRev/f1-data-project/actions/workflows/ci.yml/badge.svg)](https://github.com/NicoTheRev/f1-data-project/actions/workflows/ci.yml)

Pipeline de datos de Fórmula 1 a partir de la API pública [OpenF1](https://openf1.org).

```
OpenF1 API ──> Mage ──> GCS (Parquet) ──> BigQuery (tabla externa) ──> dbt (staging y marts) ──> Streamlit
```

Cubre sesiones, eventos, pilotos, resultados, vueltas, neumáticos, paradas y clima de la temporada 2026.

## Estructura

| Ruta | Contenido |
|---|---|
| `Dockerfile`, `docker-compose.yml` | Mage, con dbt en un entorno propio |
| `f1_pipeline/` | Proyecto de Mage: pipelines `f1_refresh` y `f1_api_to_gcs` |
| `f1_dbt/` | Proyecto de dbt |
| `dashboard/` | Dashboard de Streamlit |
| `tests/` | Tests de la ingesta, los modelos y el dashboard |

## Requisitos

- Docker con Compose. Python 3.12 solo hace falta para usar dbt fuera de Mage y para los tests.
- Un proyecto de GCP con un bucket y BigQuery.
- Una cuenta de servicio con permiso para escribir en el bucket, leerlo, y ejecutar consultas y crear tablas en BigQuery.

Guarda la llave en `gcp_credentials/mage-service-account.json` (ignorada por git).

Para usar tu propio GCP, cambia estos valores:

| Valor | Archivo |
|---|---|
| Bucket (`f1-data-lake-raw`) | `metadata.yaml` de los dos pipelines, en `f1_pipeline/pipelines/`, y `f1_dbt/models/staging/src_f1.yml` |
| Proyecto y región | `f1_dbt/profiles.yml` y `F1_DATASET` en `docker-compose.yml` |
| Proyecto de la fuente | `f1_dbt/models/staging/src_f1.yml` |

## Ejecución

```bash
docker compose up -d --build
```

Mage queda en <http://localhost:6789> y el dashboard en <http://localhost:8501>.

> Mage arranca sin autenticación: no expongas el puerto 6789 fuera de tu equipo.

### Actualización completa: `f1_refresh`

Descarga lo nuevo de todos los endpoints, crea las tablas externas que falten, reconstruye los
modelos de dbt y ejecuta sus tests. Para lanzarlo a mano:

```bash
docker compose exec mage mage run f1_pipeline f1_refresh
```

La primera carga de una temporada tarda unos 30 minutos por el límite de peticiones de la API;
las siguientes, unos pocos.

Se ejecuta solo **los lunes a las 12:00 UTC**, si Mage está en marcha. Si estaba apagado, recupera
la última ejecución pendiente al arrancar. El horario está en
`f1_pipeline/pipelines/f1_refresh/triggers.yaml`; para pausarlo, cambia `status` a `inactive`.

Usa el año en curso. Para cargar otra temporada:

```bash
docker compose exec mage mage run f1_pipeline f1_refresh --runtime-vars '{"year": 2025}'
```

### Dashboard

Muestra datos después del primer `f1_refresh`. Tiene cuatro vistas:

- **Gran premio:** en carrera, resultado con la estrategia de neumáticos, ritmo y degradación; en
  clasificación, tiempos por ronda, diferencia con la pole y posiciones ganadas en carrera.
- **Campeonato:** puntos acumulados de pilotos y equipos.
- **Cara a cara:** dos pilotos comparados en toda la temporada.
- **Paradas:** tiempo detenido por equipo y piloto, y las paradas más rápidas.

La degradación es una estimación: un ajuste por mínimos cuadrados separa el desgaste del piloto y del
avance de la carrera. No se muestra en carreras mojadas ni cuando los datos no permiten calcularla.

Las consultas se guardan en caché durante 24 horas. Para ver antes los datos nuevos, reinícialo con
`docker compose restart dashboard`.

Fuera de Docker puede leer la llave de los secretos de Streamlit, en una sección `[gcp_service_account]` con
los campos del JSON. Usa una cuenta de servicio propia, que solo pueda leer `f1_analytics` y lanzar consultas.

### Un solo endpoint: `f1_api_to_gcs`

| Variable | Valor inicial | Uso |
|---|---|---|
| `endpoint` | `sessions` | `sessions`, `meetings`, `drivers`, `session_result`, `laps`, `stints`, `pit` o `weather` |
| `year` | `2026` | Temporada |
| `bucket` | `f1-data-lake-raw` | Bucket de destino |
| `full_refresh` | `false` | Con `true`, vuelve a descargar las sesiones ya guardadas |

```bash
docker compose exec mage mage run f1_pipeline f1_api_to_gcs --runtime-vars '{"endpoint": "laps", "full_refresh": true}'
```

`sessions` y `meetings` se guardan en un archivo por temporada, que cada ejecución reemplaza. Los
demás, en un archivo por sesión, y solo se descargan las sesiones terminadas que faltan.

### dbt fuera de Mage

Para desarrollar modelos, con los datos ya cargados:

```bash
python3.12 -m venv dbt-env
source dbt-env/bin/activate
pip install -r f1_dbt/requirements.txt
cd f1_dbt
dbt deps --profiles-dir .
dbt run-operation stage_external_sources --profiles-dir .
dbt build --profiles-dir .
```

`stage_external_sources` no toca las tablas externas que ya existen. Para reemplazarlas tras cambiar
su definición, añade `--vars 'ext_full_refresh: true'`; no afecta a los archivos del bucket.

## Añadir un endpoint

1. Regístralo en `ENDPOINTS` (`f1_pipeline/utils/openf1.py`) con su alcance (`year` o `session`), columnas y tipos.
2. Ejecuta el pipeline con ese `endpoint`.
3. Declara su tabla externa en `f1_dbt/models/staging/src_f1.yml` y crea sus modelos.
4. Añade registros de ejemplo en `tests/conftest.py`.

## Tests

```bash
pip install -r tests/requirements.txt
python -m pytest tests
```

No necesitan credenciales: los modelos de dbt se traducen a DuckDB y se ejecutan sobre datos de
ejemplo. GitHub Actions los ejecuta en cada push.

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
