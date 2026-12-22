
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select date
from "neondb"."public"."gold_station_coverage"
where date is null



  
  
      
    ) dbt_internal_test