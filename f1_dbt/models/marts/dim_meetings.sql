-- models/marts/dim_meetings.sql

select * from {{ ref('stg_meetings') }}
