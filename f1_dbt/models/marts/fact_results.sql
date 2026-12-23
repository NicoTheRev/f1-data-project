-- models/marts/fact_results.sql
-- Un registro por piloto y sesión.

select
    concat(cast(results.session_id as STRING), '-', cast(results.driver_number as STRING)) as result_id,
    results.session_id,
    drivers.driver_id,
    results.driver_number,
    drivers.team_name,
    drivers.team_colour,
    results.finishing_position,
    results.laps_completed,
    results.points,
    results.is_dnf,
    results.is_dns,
    results.is_dsq,
    results.duration_seconds,
    results.q1_seconds,
    results.q2_seconds,
    results.q3_seconds,
    results.gap_to_leader_seconds,
    results.laps_behind_leader
from {{ ref('stg_session_results') }} as results
left join {{ ref('stg_session_drivers') }} as drivers
    on results.session_id = drivers.session_id
    and results.driver_number = drivers.driver_number
