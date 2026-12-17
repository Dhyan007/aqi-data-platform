
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    

select
    station_id as unique_field,
    count(*) as n_records

from "aqi_metadata"."public"."gold_station_metadata"
where station_id is not null
group by station_id
having count(*) > 1



  
  
      
    ) dbt_internal_test