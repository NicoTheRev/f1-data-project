-- models/marts/dim_drivers.sql
-- Un registro por piloto, con los datos de su sesión más reciente.
-- El equipo de cada sesión está en las tablas de hechos.

select
    drivers.driver_id,
    drivers.full_name,
    drivers.driver_code,
    drivers.driver_number as latest_driver_number,
    drivers.team_name as latest_team_name,
    drivers.team_colour as latest_team_colour,
    drivers.headshot_url
from {{ ref('stg_session_drivers') }} as drivers
inner join {{ ref('stg_sessions') }} as sessions
    on drivers.session_id = sessions.session_id
qualify row_number() over (
    partition by drivers.driver_id
    order by sessions.session_started_at desc, drivers.driver_number
) = 1
