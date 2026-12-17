
  
    

  create  table "aqi_metadata"."public"."gold_station_metadata__dbt_tmp"
  
  
    as
  
  (
    

SELECT
    id AS station_id,
    name AS station_name,
    locality,
    country_name,
    latitude,
    longitude,
    is_monitor
FROM "aqi_metadata"."public"."locations"
  );
  