-- models/staging/stg_laps.sql

select
    session_key as session_id,
    driver_number,
    lap_number,
    cast(date_start as TIMESTAMP) as lap_started_at,
    lap_duration as lap_seconds,
    duration_sector_1 as sector_1_seconds,
    duration_sector_2 as sector_2_seconds,
    duration_sector_3 as sector_3_seconds,
    i1_speed as intermediate_1_speed_kmh,
    i2_speed as intermediate_2_speed_kmh,
    st_speed as speed_trap_kmh,
    is_pit_out_lap,
    -- La vuelta de entrada a boxes es la anterior a una de salida. No se usa ext_pit porque
    -- su lap_number es la vuelta de entrada en carrera, pero la de salida en las demás sesiones
    coalesce(
        lead(is_pit_out_lap) over (partition by session_key, driver_number order by lap_number),
        false
    ) as is_pit_in_lap
from {{ source('f1_raw', 'ext_laps') }}
