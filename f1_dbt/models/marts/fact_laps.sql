-- models/marts/fact_laps.sql
-- Un registro por vuelta, con el neumático que llevaba el piloto.

select
    concat(
        cast(laps.session_id as STRING), '-',
        cast(laps.driver_number as STRING), '-',
        cast(laps.lap_number as STRING)
    ) as lap_id,
    laps.session_id,
    drivers.driver_id,
    laps.driver_number,
    drivers.team_name,
    laps.lap_number,
    laps.lap_started_at,
    laps.lap_seconds,
    laps.sector_1_seconds,
    laps.sector_2_seconds,
    laps.sector_3_seconds,
    laps.intermediate_1_speed_kmh,
    laps.intermediate_2_speed_kmh,
    laps.speed_trap_kmh,
    laps.is_pit_out_lap,
    laps.is_pit_in_lap,
    stints.stint_number,
    stints.tyre_compound,
    stints.tyre_age_at_start_laps + laps.lap_number - stints.first_lap_number as tyre_age_laps
from {{ ref('stg_laps') }} as laps
left join {{ ref('stg_session_drivers') }} as drivers
    on laps.session_id = drivers.session_id
    and laps.driver_number = drivers.driver_number
left join {{ ref('stg_stints') }} as stints
    on laps.session_id = stints.session_id
    and laps.driver_number = stints.driver_number
    and laps.lap_number between stints.first_lap_number and stints.last_lap_number
-- Algunos stints de la API se solapan; la vuelta se asigna al más reciente
qualify row_number() over (
    partition by laps.session_id, laps.driver_number, laps.lap_number
    order by stints.stint_number desc
) = 1
