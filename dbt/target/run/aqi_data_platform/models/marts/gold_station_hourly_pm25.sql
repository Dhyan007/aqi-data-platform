
  
    

  create  table "aqi_metadata"."public"."gold_station_hourly_pm25__dbt_tmp"
  
  
    as
  
  (
    

SELECT
    station_id,
    DATE_TRUNC('hour', observed_at) AS hour,
    AVG(value) AS pm25_mean,
    MIN(value) AS pm25_min,
    MAX(value) AS pm25_max,
    COUNT(*) AS measurement_count,
    FALSE AS missing_flag
FROM "aqi_metadata"."public"."silver_air_quality_measurements"
WHERE quality_flag = 'valid'
  AND LOWER(pollutant) = 'pm25'
  AND observed_at <= CURRENT_TIMESTAMP
GROUP BY
    station_id,
    DATE_TRUNC('hour', observed_at)
  );
  