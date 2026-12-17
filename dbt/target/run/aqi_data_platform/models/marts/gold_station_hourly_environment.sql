
  
    

  create  table "aqi_metadata"."public"."gold_station_hourly_environment__dbt_tmp"
  
  
    as
  
  (
    

SELECT
    pm.station_id,
    pm.hour,

    pm.pm25_mean,
    pm.pm25_min,
    pm.pm25_max,
    pm.measurement_count,
    pm.missing_flag,

    weather.temperature,
    weather.relative_humidity,
    weather.wind_speed,
    weather.wind_direction,
    weather.precipitation,
    weather.surface_pressure

FROM "aqi_metadata"."public"."gold_station_hourly_pm25" AS pm

LEFT JOIN "aqi_metadata"."public"."gold_station_hourly_weather" AS weather
    ON pm.station_id = weather.station_id
   AND pm.hour = weather.hour
  );
  