
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select pm25_mean
from "aqi_metadata"."public"."gold_station_hourly_pm25"
where pm25_mean is null



  
  
      
    ) dbt_internal_test