
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  SELECT
    station_id,
    hour,
    COUNT(*) AS row_count
FROM "aqi_metadata"."public"."gold_station_hourly_pm25"
GROUP BY
    station_id,
    hour
HAVING COUNT(*) > 1
  
  
      
    ) dbt_internal_test