
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    

with child as (
    select station_id as from_field
    from "aqi_metadata"."public"."gold_station_hourly_pm25"
    where station_id is not null
),

parent as (
    select station_id as to_field
    from "aqi_metadata"."public"."gold_station_metadata"
)

select
    from_field

from child
left join parent
    on child.from_field = parent.to_field

where parent.to_field is null



  
  
      
    ) dbt_internal_test