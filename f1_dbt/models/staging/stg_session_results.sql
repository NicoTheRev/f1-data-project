-- models/staging/stg_session_results.sql
-- En clasificación, duration y gap_to_leader son listas JSON con los valores de Q1, Q2 y Q3.

select
    session_key as session_id,
    driver_number,
    -- Alguna posición llega como código de texto; queda nula
    safe_cast(position as INT64) as finishing_position,
    number_of_laps as laps_completed,
    points,
    dnf as is_dnf,
    dns as is_dns,
    dsq as is_dsq,

    safe_cast(duration as FLOAT64) as duration_seconds,
    safe_cast(json_extract_scalar(duration, '$[0]') as FLOAT64) as q1_seconds,
    safe_cast(json_extract_scalar(duration, '$[1]') as FLOAT64) as q2_seconds,
    safe_cast(json_extract_scalar(duration, '$[2]') as FLOAT64) as q3_seconds,

    -- La diferencia llega en segundos o, para los doblados, como "+1 LAP"
    safe_cast(gap_to_leader as FLOAT64) as gap_to_leader_seconds,
    safe_cast(regexp_extract(gap_to_leader, r'^\+([0-9]+) LAP') as INT64) as laps_behind_leader
from {{ source('f1_raw', 'ext_session_result') }}
