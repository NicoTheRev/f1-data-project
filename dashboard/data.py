"""Consultas del dashboard sobre los marts de dbt."""
import os

import streamlit as st
from google.cloud import bigquery

DATASET = os.environ.get('F1_DATASET', 'f1-telemetry-pipeline-499103.f1_analytics')

SEASONS = """
select distinct sessions.season_year
from fact_sessions as sessions
inner join fact_results as results on sessions.session_id = results.session_id
where sessions.session_type = 'Race'
order by sessions.season_year desc
"""

TEAMS = """
select results.team_name, max(results.team_colour) as team_colour
from fact_results as results
inner join fact_sessions as sessions on results.session_id = sessions.session_id
where sessions.season_year = @season and results.team_name is not null
group by results.team_name
"""

# Carreras, sprints y sus clasificaciones, con resultados
SESSIONS = """
select
    sessions.session_id,
    sessions.meeting_id,
    meetings.meeting_name,
    sessions.session_name,
    sessions.session_started_at,
    weather.avg_track_temperature_c,
    weather.rain_sample_ratio
from fact_sessions as sessions
inner join dim_meetings as meetings on sessions.meeting_id = meetings.meeting_id
left join fact_session_weather as weather on sessions.session_id = weather.session_id
where sessions.season_year = @season
    and sessions.session_type in ('Race', 'Qualifying')
    and sessions.session_id in (select session_id from fact_results)
order by sessions.session_started_at desc
"""

# Todos los resultados de la temporada en carrera y clasificación
RESULTS = """
select
    results.session_id,
    sessions.meeting_id,
    sessions.session_name,
    meetings.meeting_name,
    meetings.meeting_started_at,
    drivers.full_name,
    results.team_name,
    results.finishing_position,
    results.laps_completed,
    results.q1_seconds,
    results.q2_seconds,
    results.q3_seconds,
    results.gap_to_leader_seconds,
    results.laps_behind_leader,
    results.points,
    results.is_dnf,
    results.is_dns,
    results.is_dsq
from fact_results as results
inner join fact_sessions as sessions on results.session_id = sessions.session_id
inner join dim_meetings as meetings on sessions.meeting_id = meetings.meeting_id
inner join dim_drivers as drivers on results.driver_id = drivers.driver_id
where sessions.season_year = @season
    and sessions.session_type in ('Race', 'Qualifying')
order by results.finishing_position is null, results.finishing_position, results.laps_completed desc
"""

_LAPS = """
select
    laps.session_id,
    drivers.full_name,
    laps.lap_number,
    laps.lap_seconds,
    laps.is_pit_in_lap,
    laps.is_pit_out_lap,
    laps.stint_number,
    laps.tyre_compound,
    laps.tyre_age_laps
from fact_laps as laps
inner join dim_drivers as drivers on laps.driver_id = drivers.driver_id
"""

LAPS = _LAPS + """
where laps.session_id = @session_id
order by drivers.full_name, laps.lap_number
"""

DUEL_LAPS = _LAPS + """
inner join fact_sessions as sessions on laps.session_id = sessions.session_id
where sessions.season_year = @season
    and sessions.session_name = 'Race'
    and drivers.full_name in (@first, @second)
"""

PIT_STOPS = """
select
    stops.session_id,
    meetings.meeting_name,
    drivers.full_name,
    stops.team_name,
    stops.lap_number,
    stops.pit_lane_seconds,
    stops.stationary_seconds
from fact_pit_stops as stops
inner join fact_sessions as sessions on stops.session_id = sessions.session_id
inner join dim_meetings as meetings on sessions.meeting_id = meetings.meeting_id
inner join dim_drivers as drivers on stops.driver_id = drivers.driver_id
where sessions.season_year = @season
    and sessions.session_type = 'Race'
"""


@st.cache_resource
def _client():
    return bigquery.Client(project=DATASET.split('.')[0])


@st.cache_data(ttl='1h', show_spinner='Consultando BigQuery…')
def run_query(sql, **params):
    """Ejecuta una consulta. Los parámetros pueden ser enteros o textos."""
    config = bigquery.QueryJobConfig(
        default_dataset=DATASET,
        query_parameters=[
            bigquery.ScalarQueryParameter(name, 'INT64' if isinstance(value, int) else 'STRING', value)
            for name, value in params.items()
        ],
    )
    return _client().query(sql, job_config=config).to_dataframe(create_bqstorage_client=False)
