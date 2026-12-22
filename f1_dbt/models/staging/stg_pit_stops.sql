-- models/staging/stg_pit_stops.sql

select
    session_key as session_id,
    driver_number,
    lap_number,
    cast(date as TIMESTAMP) as pit_at,
    lane_duration as pit_lane_seconds,
    stop_duration as stationary_seconds
from {{ source('f1_raw', 'ext_pit') }}
