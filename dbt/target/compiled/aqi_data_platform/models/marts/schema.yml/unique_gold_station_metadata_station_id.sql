
    
    

select
    station_id as unique_field,
    count(*) as n_records

from "aqi_metadata"."public"."gold_station_metadata"
where station_id is not null
group by station_id
having count(*) > 1


