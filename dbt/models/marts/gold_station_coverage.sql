{{ config(materialized='table') }}

SELECT
    station_id,
    DATE(hour) AS date,
    24 AS expected_hours,
    COUNT(DISTINCT hour) AS observed_hours,

    ROUND(
        COUNT(DISTINCT hour) * 100.0 / 24.0,
        2
    ) AS coverage_percentage

FROM {{ ref('gold_station_hourly_pm25') }}

GROUP BY
    station_id,
    DATE(hour)
    