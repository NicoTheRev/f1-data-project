-- models/staging/stg_weather.sql
-- La API repite algunas muestras idénticas, de ahí el distinct.

select distinct
    session_key as session_id,
    cast(date as TIMESTAMP) as measured_at,
    air_temperature as air_temperature_c,
    -- Un 0 exacto es un fallo del sensor: aparece suelto entre lecturas normales
    nullif(track_temperature, 0) as track_temperature_c,
    humidity as humidity_pct,
    pressure as pressure_mbar,
    rainfall > 0 as is_raining,
    wind_direction as wind_direction_degrees,
    wind_speed as wind_speed_ms
from {{ source('f1_raw', 'ext_weather') }}
