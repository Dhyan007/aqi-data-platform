

SELECT
    id AS station_id,
    name AS station_name,
    locality,
    country_name,
    latitude,
    longitude,
    is_monitor
FROM "neondb"."public"."locations"