
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select station_id
from "aqi_metadata"."public"."gold_station_hourly_weather"
where station_id is null



  
  
      
    ) dbt_internal_test