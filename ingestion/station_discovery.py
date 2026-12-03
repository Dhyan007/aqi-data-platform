import logging
import time
from datetime import datetime, timedelta, timezone

from ingestion.database import get_connection
from ingestion.openaq_client import get_sensors
from config.logging import setup_logging


logger = logging.getLogger(__name__)

DAYS_LOOKBACK = 30
REQUEST_DELAY = 0.2


def get_active_stations():
    """Fetch active monitoring stations from PostgreSQL."""

    cutoff = datetime.now(timezone.utc) - timedelta(days=DAYS_LOOKBACK)

    conn = get_connection()

    try:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    id,
                    name,
                    locality,
                    latitude,
                    longitude,
                    datetime_first,
                    datetime_last
                FROM locations
                WHERE is_monitor = TRUE
                  AND datetime_last >= %s
                ORDER BY datetime_last DESC;
                """,
                (cutoff,),
            )

            return cursor.fetchall()

    finally:
        conn.close()


def find_pm25_sensor(location_id):
    """Return the first PM2.5 sensor found at a location."""

    response = get_sensors(location_id)
    sensors = response.get("results", [])

    for sensor in sensors:
        parameter = sensor.get("parameter") or {}

        if parameter.get("name", "").lower() == "pm25":
            return sensor.get("id")

    return None


def discover_pm25_stations():
    """Find active stations with at least one PM2.5 sensor."""

    stations = get_active_stations()

    logger.info("Found %d active candidate stations", len(stations))

    pm25_stations = []

    for index, station in enumerate(stations, start=1):
        (
            location_id,
            name,
            locality,
            latitude,
            longitude,
            datetime_first,
            datetime_last,
        ) = station

        try:
            sensor_id = find_pm25_sensor(location_id)

            if sensor_id is not None:
                pm25_stations.append(
                    {
                        "location_id": location_id,
                        "name": name,
                        "locality": locality,
                        "latitude": latitude,
                        "longitude": longitude,
                        "pm25_sensor_id": sensor_id,
                        "datetime_first": datetime_first,
                        "datetime_last": datetime_last,
                    }
                )

                logger.info(
                    "PM2.5 station found: %s (location_id=%s)",
                    name,
                    location_id,
                )

        except Exception:
            logger.exception(
                "Failed to inspect sensors for location_id=%s",
                location_id,
            )

        if index < len(stations):
            time.sleep(REQUEST_DELAY)

    pm25_stations.sort(
        key=lambda station: station["datetime_last"],
        reverse=True,
    )

    return pm25_stations


def print_station_table(stations):
    """Print discovered PM2.5 stations in a formatted table."""

    columns = [
        "location_id",
        "name",
        "locality",
        "latitude",
        "longitude",
        "pm25_sensor_id",
        "datetime_first",
        "datetime_last",
    ]

    rows = []

    for station in stations:
        rows.append(
            [
                str(station["location_id"]),
                str(station["name"] or ""),
                str(station["locality"] or ""),
                str(station["latitude"] or ""),
                str(station["longitude"] or ""),
                str(station["pm25_sensor_id"]),
                str(station["datetime_first"] or ""),
                str(station["datetime_last"] or ""),
            ]
        )

    if not rows:
        print("\nNo active PM2.5 stations found.")
        return

    widths = [
        max(len(columns[i]), *(len(row[i]) for row in rows))
        for i in range(len(columns))
    ]

    header = " | ".join(
        columns[i].ljust(widths[i])
        for i in range(len(columns))
    )

    separator = "-+-".join("-" * width for width in widths)

    print("\n" + header)
    print(separator)

    for row in rows:
        print(
            " | ".join(
                row[i].ljust(widths[i])
                for i in range(len(columns))
            )
        )

    print(f"\nTotal PM2.5 stations discovered: {len(rows)}")


def main():
    setup_logging()

    logger.info("Starting PM2.5 station discovery")

    stations = discover_pm25_stations()

    print_station_table(stations)

    logger.info(
        "Station discovery completed. Found %d PM2.5 stations",
        len(stations),
    )


if __name__ == "__main__":
    main()