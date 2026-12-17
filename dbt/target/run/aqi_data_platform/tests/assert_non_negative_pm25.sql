
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  SELECT *
FROM "aqi_metadata"."public"."gold_station_hourly_pm25"
WHERE pm25_mean < 0
  
  
      
    ) dbt_internal_test