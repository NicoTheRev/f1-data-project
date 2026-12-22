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

# Carreras y sprints con resultados
RACES = """
select
    sessions.session_id,
    meetings.meeting_name,
    sessions.session_name,
    sessions.session_started_at,
    weather.avg_track_temperature_c,
    weather.rain_sample_ratio
from fact_sessions as sessions
inner join dim_meetings as meetings on sessions.meeting_id = meetings.meeting_id
left join fact_session_weather as weather on sessions.session_id = weather.session_id
where sessions.season_year = @season
    and sessions.session_type = 'Race'
    and sessions.session_id in (select session_id from fact_results)
order by sessions.session_started_at desc
"""

POINTS = """
select
    meetings.meeting_name,
    meetings.meeting_started_at,
    drivers.full_name,
    results.team_name,
    sum(results.points) as points
from fact_results as results
inner join fact_sessions as sessions on results.session_id = sessions.session_id
inner join dim_meetings as meetings on sessions.meeting_id = meetings.meeting_id
inner join dim_drivers as drivers on results.driver_id = drivers.driver_id
where sessions.season_year = @season
    and sessions.session_type = 'Race'
group by 1, 2, 3, 4
"""

RESULTS = """
select
    results.finishing_position,
    drivers.full_name,
    results.team_name,
    results.laps_completed,
    results.gap_to_leader_seconds,
    results.laps_behind_leader,
    results.points,
    results.is_dnf,
    results.is_dns,
    results.is_dsq
from fact_results as results
inner join dim_drivers as drivers on results.driver_id = drivers.driver_id
where results.session_id = @session_id
order by results.finishing_position is null, results.finishing_position, results.laps_completed desc
"""

LAPS = """
select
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
where laps.session_id = @session_id
order by drivers.full_name, laps.lap_number
"""


@st.cache_resource
def _client():
    return bigquery.Client(project=DATASET.split('.')[0])


@st.cache_data(ttl='1h', show_spinner='Consultando BigQuery…')
def run_query(sql, **params):
    """Ejecuta una consulta. Todos los parámetros son enteros."""
    config = bigquery.QueryJobConfig(
        default_dataset=DATASET,
        query_parameters=[bigquery.ScalarQueryParameter(name, 'INT64', value) for name, value in params.items()],
    )
    return _client().query(sql, job_config=config).to_dataframe(create_bqstorage_client=False)
