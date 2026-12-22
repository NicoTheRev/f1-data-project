-- models/marts/fact_pit_stops.sql
-- Un registro por paso por el pit lane, en cualquier tipo de sesión.

select
    concat(
        cast(pit_stops.session_id as STRING), '-',
        cast(pit_stops.driver_number as STRING), '-',
        cast(pit_stops.lap_number as STRING)
    ) as pit_stop_id,
    pit_stops.session_id,
    drivers.driver_id,
    pit_stops.driver_number,
    drivers.team_name,
    pit_stops.lap_number,
    pit_stops.pit_at,
    pit_stops.pit_lane_seconds,
    pit_stops.stationary_seconds
from {{ ref('stg_pit_stops') }} as pit_stops
left join {{ ref('stg_session_drivers') }} as drivers
    on pit_stops.session_id = drivers.session_id
    and pit_stops.driver_number = drivers.driver_number
