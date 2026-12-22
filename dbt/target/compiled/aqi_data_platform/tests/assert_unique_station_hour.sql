SELECT
    station_id,
    hour,
    COUNT(*) AS row_count
FROM "neondb"."public"."gold_station_hourly_pm25"
GROUP BY
    station_id,
    hour
HAVING COUNT(*) > 1