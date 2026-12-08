
import argparse
import json
import logging
from datetime import datetime, time
from pathlib import Path

import yaml

from ingestion.checkpoint import (
    load_checkpoint,
    save_checkpoint,
    is_completed,
    mark_completed,
)
from ingestion.openaq_client import get_hourly_measurements
from ingestion.open_meteo_client import get_historical_weather
from config.logging import setup_logging


logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent

STATIONS_FILE = PROJECT_ROOT / "config" / "stations.yaml"
CHECKPOINT_FILE = (
    PROJECT_ROOT / "data" / "metadata" / "backfill_checkpoint.json"
)

OPENAQ_RAW_DIR = PROJECT_ROOT / "data" / "raw" / "openaq"
OPEN_METEO_RAW_DIR = PROJECT_ROOT / "data" / "raw" / "open_meteo"


def load_stations():
    """Read curated stations from YAML."""
    with STATIONS_FILE.open("r", encoding="utf-8") as file:
        config = yaml.safe_load(file) or {}

    stations = config.get("stations", [])

    if not stations:
        raise ValueError("No stations found in config/stations.yaml")

    return stations


def save_raw_response(directory, station_id, start_date, end_date, data):
    """Save an API response as JSON."""
    directory.mkdir(parents=True, exist_ok=True)

    filename = f"{station_id}_{start_date}_{end_date}.json"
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


def run_backfill(start_date, end_date):
    """Backfill OpenAQ measurements and Open-Meteo weather."""
    stations = load_stations()

    checkpoint = load_checkpoint(CHECKPOINT_FILE)

    # OpenAQ expects ISO timestamps.
    datetime_from = f"{start_date}T00:00:00Z"
    datetime_to = f"{end_date}T23:59:59Z"

    logger.info("Starting backfill")
    logger.info("Date range: %s to %s", start_date, end_date)
    logger.info("Stations to process: %s", len(stations))

    for station in stations:
        station_id = station["station_id"]
        station_name = station["name"]

        logger.info(
            "Processing station %s: %s",
            station_id,
            station_name,
        )

        # -------------------------------------------------
        # 1. OpenAQ PM2.5 measurements
        # -------------------------------------------------

        openaq_key = (
            f"{station_id}:openaq:{start_date}:{end_date}"
        )

        if is_completed(checkpoint, openaq_key):
            logger.info(
                "OpenAQ already completed for station %s. Skipping.",
                station_id,
            )
        else:
            try:
                sensor_id = station["pm25_sensor_id"]

                data = get_hourly_measurements(
                    sensor_id=sensor_id,
                    datetime_from=datetime_from,
                    datetime_to=datetime_to,
                )

                output_path = save_raw_response(
                    OPENAQ_RAW_DIR,
                    station_id,
                    start_date,
                    end_date,
                    data,
                )

                record_count = len(data.get("results", []))

                mark_completed(
                    checkpoint,
                    openaq_key,
                    {
                        "station_name": station_name,
                        "sensor_id": sensor_id,
                        "records": record_count,
                        "file": str(output_path.relative_to(PROJECT_ROOT)),
                        "completed_at": datetime.now().astimezone().isoformat(),
                    },
                )

                save_checkpoint(CHECKPOINT_FILE, checkpoint)

                logger.info(
                    "OpenAQ completed for station %s: %s records",
                    station_id,
                    record_count,
                )

            except Exception:
                logger.exception(
                    "OpenAQ backfill failed for station %s",
                    station_id,
                )

        # -------------------------------------------------
        # 2. Open-Meteo historical weather
        # -------------------------------------------------

        weather_key = (
            f"{station_id}:open_meteo:{start_date}:{end_date}"
        )

        if is_completed(checkpoint, weather_key):
            logger.info(
                "Open-Meteo already completed for station %s. Skipping.",
                station_id,
            )
        else:
            try:
                data = get_historical_weather(
                    latitude=station["latitude"],
                    longitude=station["longitude"],
                    start_date=start_date,
                    end_date=end_date,
                )

                output_path = save_raw_response(
                    OPEN_METEO_RAW_DIR,
                    station_id,
                    start_date,
                    end_date,
                    data,
                )

                record_count = len(
                    data.get("hourly", {}).get("time", [])
                )

                mark_completed(
                    checkpoint,
                    weather_key,
                    {
                        "station_name": station_name,
                        "records": record_count,
                        "file": str(output_path.relative_to(PROJECT_ROOT)),
                        "completed_at": datetime.now().astimezone().isoformat(),
                    },
                )

                save_checkpoint(CHECKPOINT_FILE, checkpoint)

                logger.info(
                    "Open-Meteo completed for station %s: %s records",
                    station_id,
                    record_count,
                )

            except Exception:
                logger.exception(
                    "Open-Meteo backfill failed for station %s",
                    station_id,
                )

    logger.info("Backfill run finished")


def main():
    setup_logging()

    parser = argparse.ArgumentParser(
        description="Backfill OpenAQ and Open-Meteo data."
    )

    parser.add_argument(
        "--start-date",
        required=True,
        help="Start date in YYYY-MM-DD format",
    )

    parser.add_argument(
        "--end-date",
        required=True,
        help="End date in YYYY-MM-DD format",
    )

    args = parser.parse_args()

    try:
        start = datetime.strptime(args.start_date, "%Y-%m-%d").date()
        end = datetime.strptime(args.end_date, "%Y-%m-%d").date()
    except ValueError:
        parser.error("Dates must use YYYY-MM-DD format")

    if start > end:
        parser.error("start-date must be before or equal to end-date")

    run_backfill(
        start_date=start.isoformat(),
        end_date=end.isoformat(),
    )


if __name__ == "__main__":
    main()
