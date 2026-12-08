
import argparse
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from config.logging import setup_logging
from ingestion.openaq_client import get_hourly_measurements
from ingestion.open_meteo_client import get_recent_weather


logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent

STATIONS_FILE = PROJECT_ROOT / "config" / "stations.yaml"

OPENAQ_RAW_DIR = (
    PROJECT_ROOT / "data" / "raw" / "openaq" / "incremental"
)

OPEN_METEO_RAW_DIR = (
    PROJECT_ROOT / "data" / "raw" / "open_meteo" / "incremental"
)


def load_stations():
    """Load curated stations from YAML."""
    with STATIONS_FILE.open("r", encoding="utf-8") as file:
        config = yaml.safe_load(file) or {}

    stations = config.get("stations", [])

    if not stations:
        raise ValueError("No stations found in config/stations.yaml")

    return stations


def save_raw_response(directory, filename, data):
    """Save API response as JSON."""
    directory.mkdir(parents=True, exist_ok=True)

    output_path = directory / filename
    temp_path = output_path.with_name(output_path.name + ".tmp")

    try:
        with temp_path.open("w", encoding="utf-8") as file:
            json.dump(data, file, indent=2, ensure_ascii=False)
            file.write("\n")
            file.flush()

        temp_path.replace(output_path)

    finally:
        if temp_path.exists():
            temp_path.unlink()

    logger.info("Saved raw response: %s", output_path)

    return output_path


def run_incremental(lookback_hours=48):
    """Fetch incremental air-quality and weather data."""
    if lookback_hours <= 0:
        raise ValueError("lookback_hours must be greater than zero")

    stations = load_stations()

    datetime_to = datetime.now(timezone.utc)
    datetime_from = datetime_to - timedelta(hours=lookback_hours)

    # One timestamp shared by all files in this run.
    run_timestamp = datetime_to.strftime("%Y%m%dT%H%M%SZ")

    # OpenAQ API accepts ISO timestamps.
    openaq_from = datetime_from.isoformat()
    openaq_to = datetime_to.isoformat()

    logger.info("Starting incremental ingestion")
    logger.info("Stations: %s", len(stations))
    logger.info("Lookback hours: %s", lookback_hours)
    logger.info("UTC window: %s to %s", openaq_from, openaq_to)
    logger.info("Run timestamp: %s", run_timestamp)

    successful_openaq = 0
    successful_weather = 0
    failed_stations = 0

    for station in stations:
        station_id = station["station_id"]
        station_name = station["name"]

        logger.info(
            "Processing station %s: %s",
            station_id,
            station_name,
        )

        station_failed = False

        # ---------------------------------------------
        # 1. OpenAQ incremental measurements
        # ---------------------------------------------
        try:
            data = get_hourly_measurements(
                station["pm25_sensor_id"],
                openaq_from,
                openaq_to,
            )

            filename = f"{station_id}_{run_timestamp}.json"

            save_raw_response(
                OPENAQ_RAW_DIR,
                filename,
                data,
            )

            record_count = len(data.get("results", []))

            logger.info(
                "OpenAQ success | station=%s | records=%s",
                station_id,
                record_count,
            )

            successful_openaq += 1

        except Exception:
            logger.exception(
                "OpenAQ failed for station %s (%s)",
                station_id,
                station_name,
            )
            station_failed = True

        # ---------------------------------------------
        # 2. Open-Meteo recent + forecast weather
        # ---------------------------------------------
        try:
            data = get_recent_weather(
                latitude=station["latitude"],
                longitude=station["longitude"],
                past_days=2,
                forecast_days=1,
            )

            filename = f"{station_id}_{run_timestamp}.json"

            save_raw_response(
                OPEN_METEO_RAW_DIR,
                filename,
                data,
            )

            record_count = len(
                data.get("hourly", {}).get("time", [])
            )

            logger.info(
                "Open-Meteo success | station=%s | records=%s",
                station_id,
                record_count,
            )

            successful_weather += 1

        except Exception:
            logger.exception(
                "Open-Meteo failed for station %s (%s)",
                station_id,
                station_name,
            )
            station_failed = True

        if station_failed:
            failed_stations += 1

    logger.info("=" * 55)
    logger.info("Incremental ingestion summary")
    logger.info("Total stations: %s", len(stations))
    logger.info("OpenAQ successes: %s", successful_openaq)
    logger.info("Weather successes: %s", successful_weather)
    logger.info("Stations with errors: %s", failed_stations)
    logger.info("=" * 55)


def main():
    setup_logging()

    parser = argparse.ArgumentParser(
        description="Incremental AQI and weather ingestion"
    )

    parser.add_argument(
        "--lookback-hours",
        type=int,
        default=48,
        help="Number of hours to retrieve from OpenAQ (default: 48)",
    )

    args = parser.parse_args()

    try:
        run_incremental(args.lookback_hours)
    except Exception:
        logger.exception("Incremental ingestion failed")
        raise


if __name__ == "__main__":
    main()
