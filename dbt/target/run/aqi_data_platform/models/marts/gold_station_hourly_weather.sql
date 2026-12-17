
  
    

  create  table "aqi_metadata"."public"."gold_station_hourly_weather__dbt_tmp"
  
  
    as
  
  (
    

WITH ranked_weather AS (
    SELECT
        station_id,
        DATE_TRUNC('hour', observed_at) AS hour,
        temperature_2m,
        relative_humidity_2m,
        wind_speed_10m,
        wind_direction_10m,
        precipitation,
        surface_pressure,
        ROW_NUMBER() OVER (
            PARTITION BY station_id, DATE_TRUNC('hour', observed_at)
            ORDER BY observed_at DESC, ingested_at DESC
        ) AS row_num
    FROM "aqi_metadata"."public"."silver_weather_observations"
    WHERE quality_flag = 'valid'
)

SELECT
    station_id,
    hour,
    temperature_2m AS temperature,
    relative_humidity_2m AS relative_humidity,
    wind_speed_10m AS wind_speed,
    wind_direction_10m AS wind_direction,
    precipitation,
    surface_pressure
FROM ranked_weather
WHERE row_num = 1
  );
  