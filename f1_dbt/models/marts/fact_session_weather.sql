-- models/marts/fact_session_weather.sql
-- Un registro por sesión con el resumen del clima.

select
    session_id,
    avg(air_temperature_c) as avg_air_temperature_c,
    avg(track_temperature_c) as avg_track_temperature_c,
    min(track_temperature_c) as min_track_temperature_c,
    max(track_temperature_c) as max_track_temperature_c,
    avg(humidity_pct) as avg_humidity_pct,
    avg(wind_speed_ms) as avg_wind_speed_ms,
    countif(is_raining) / count(*) as rain_sample_ratio
from {{ ref('stg_weather') }}
group by session_id
