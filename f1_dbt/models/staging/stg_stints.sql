-- models/staging/stg_stints.sql

select
    session_key as session_id,
    driver_number,
    stint_number,
    lap_start as first_lap_number,
    lap_end as last_lap_number,
    -- Los valores sin identificar equivalen a no tener dato
    case when compound not in ('UNKNOWN', 'TEST_UNKNOWN') then compound end as tyre_compound,
    tyre_age_at_start as tyre_age_at_start_laps
from {{ source('f1_raw', 'ext_stints') }}
