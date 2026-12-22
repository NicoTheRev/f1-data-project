-- models/marts/fact_sessions.sql

{{ config(
    materialized='table'
) }}

with staging_sessions as (
    -- Traemos los datos limpios de la capa de staging
    select * from {{ ref('stg_sessions') }}
)

select
    session_id,          -- Llave foránea que conecta con futuros hechos de telemetría
    meeting_id,          -- Identifica el evento (un circuito puede tener varios en la temporada)
    circuit_id,          -- Llave foránea que conecta directamente con dim_circuits
    season_year,
    session_name,
    session_type,
    session_started_at,
    session_ended_at,
    is_cancelled,        -- Filtrar con `not is_cancelled` para contar solo sesiones no canceladas

    -- Duración programada, no el tiempo real en pista
    timestamp_diff(session_ended_at, session_started_at, MINUTE) as session_duration_minutes

from staging_sessions