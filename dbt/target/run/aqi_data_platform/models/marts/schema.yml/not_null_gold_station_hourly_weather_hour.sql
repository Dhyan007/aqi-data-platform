
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select hour
from "aqi_metadata"."public"."gold_station_hourly_weather"
where hour is null



  
  
      
    ) dbt_internal_test