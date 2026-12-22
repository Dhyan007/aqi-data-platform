
  
    

  create  table "neondb"."public"."gold_station_metadata__dbt_tmp"
  
  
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
FROM "neondb"."public"."locations"
  );
  