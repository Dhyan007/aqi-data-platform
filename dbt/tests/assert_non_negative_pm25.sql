SELECT *
FROM {{ ref('gold_station_hourly_pm25') }}
WHERE pm25_mean < 0