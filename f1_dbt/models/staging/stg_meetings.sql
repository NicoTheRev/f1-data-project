-- models/staging/stg_meetings.sql

select
    meeting_key as meeting_id,
    circuit_key as circuit_id,
    year as season_year,
    meeting_name,
    meeting_official_name,
    location,
    country_name,
    circuit_type,
    cast(date_start as TIMESTAMP) as meeting_started_at,
    cast(date_end as TIMESTAMP) as meeting_ended_at,
    is_cancelled
from {{ source('f1_raw', 'ext_meetings') }}
