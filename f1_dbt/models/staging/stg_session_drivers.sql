-- models/staging/stg_session_drivers.sql
-- Un registro por piloto y sesión: el equipo y el número pueden cambiar durante la temporada.

select
    session_key as session_id,
    driver_number,
    -- El número no identifica al piloto (un reserva puede usar varios); el nombre sí
    replace(lower(full_name), ' ', '_') as driver_id,
    full_name,
    name_acronym as driver_code,
    team_name,
    team_colour,
    headshot_url
from {{ source('f1_raw', 'ext_drivers') }}
