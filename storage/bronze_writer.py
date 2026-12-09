
import json
import hashlib
import logging
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yaml

from ingestion.database import get_connection

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
BRONZE_DIR = PROJECT_ROOT / "data" / "bronze"
STATIONS_FILE = PROJECT_ROOT / "config" / "stations.yaml"


# --------------------------------------------------
# 1. Load station configuration
# --------------------------------------------------

def load_station_config():
    with STATIONS_FILE.open("r") as file:
        config = yaml.safe_load(file)

    return {
        str(station["station_id"]): station
        for station in config["stations"]
    }


# --------------------------------------------------
# 2. Generate deterministic batch ID
# --------------------------------------------------

def generate_batch_id(source, file_path):
    """
    Generate a stable batch ID from source and file contents.
    Reprocessing the same file produces the same batch ID.
    """
    digest = hashlib.sha256()

    digest.update(source.encode())

    with file_path.open("rb") as file:
        for chunk in iter(lambda: file.read(8192), b""):
            digest.update(chunk)

    return digest.hexdigest()[:24]


# --------------------------------------------------
# 3. Flatten OpenAQ response
# --------------------------------------------------

def flatten_openaq_response(
    data,
    station_id,
    batch_id,
    ingested_at,
    sensor_id=None
):
    rows = []

    for record in data.get("results", []):
        parameter = record.get("parameter", {})
        period = record.get("period", {})

        datetime_from = period.get("datetimeFrom", {})
        datetime_to = period.get("datetimeTo", {})

        rows.append({
            "station_id": station_id,
            "sensor_id": sensor_id,
            "parameter": parameter.get("name"),
            "value": record.get("value"),
            "unit": parameter.get("units"),
            "datetime_from_utc": datetime_from.get("utc"),
            "datetime_to_utc": datetime_to.get("utc"),
            "batch_id": batch_id,
            "ingested_at": ingested_at
        })

    columns = [
        "station_id",
        "sensor_id",
        "parameter",
        "value",
        "unit",
        "datetime_from_utc",
        "datetime_to_utc",
        "batch_id",
        "ingested_at"
    ]

    df = pd.DataFrame(rows, columns=columns)

    if not df.empty:
        df["datetime_from_utc"] = pd.to_datetime(
            df["datetime_from_utc"], utc=True
        )
        df["datetime_to_utc"] = pd.to_datetime(
            df["datetime_to_utc"], utc=True
        )
        df["ingested_at"] = pd.to_datetime(
            df["ingested_at"], utc=True
        )

    return df


# --------------------------------------------------
# 4. Flatten Open-Meteo response
# --------------------------------------------------

def flatten_open_meteo_response(
    data,
    station_id,
    batch_id,
    ingested_at
):
    hourly = data.get("hourly", {})

    rows = []

    times = hourly.get("time", [])

    variables = [
        "temperature_2m",
        "relative_humidity_2m",
        "wind_speed_10m",
        "wind_direction_10m",
        "precipitation",
        "surface_pressure"
    ]

    # Validate that all variables have matching lengths.
    for variable in variables:
        if len(hourly.get(variable, [])) != len(times):
            raise ValueError(
                f"Length mismatch in Open-Meteo variable: {variable}"
            )

    for i, timestamp in enumerate(times):
        row = {
            "station_id": station_id,
            "datetime_utc": timestamp,
            "batch_id": batch_id,
            "ingested_at": ingested_at
        }

        for variable in variables:
            row[variable] = hourly[variable][i]

        rows.append(row)

    columns = [
        "station_id",
        "datetime_utc",
        *variables,
        "batch_id",
        "ingested_at"
    ]

    df = pd.DataFrame(rows, columns=columns)

    if not df.empty:
        df["datetime_utc"] = pd.to_datetime(
            df["datetime_utc"], utc=True
        )
        df["ingested_at"] = pd.to_datetime(
            df["ingested_at"], utc=True
        )

    return df


# --------------------------------------------------
# 5. Write partitioned Bronze Parquet
# --------------------------------------------------

def write_bronze_parquet(
    df,
    source,
    dataset_name,
    batch_id,
    ingested_at
):
    if df.empty:
        logger.warning("Empty DataFrame. Skipping Parquet write.")
        return None

    if source not in {"openaq", "open_meteo"}:
        raise ValueError(f"Unsupported source: {source}")

    if dataset_name not in {"measurements", "weather"}:
        raise ValueError(f"Unsupported dataset: {dataset_name}")

    date = pd.Timestamp(ingested_at)

    if date.tzinfo is None:
        date = date.tz_localize("UTC")
    else:
        date = date.tz_convert("UTC")

    output_dir = (
        BRONZE_DIR
        / source
        / dataset_name
        / f"year={date.year}"
        / f"month={date.month:02d}"
        / f"day={date.day:02d}"
    )

    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / f"batch_{batch_id}.parquet"

    df.to_parquet(
        output_path,
        engine="pyarrow",
        index=False
    )

    logger.info(
        "Bronze Parquet written: %s (%d records)",
        output_path,
        len(df)
    )

    return str(output_path.relative_to(PROJECT_ROOT))


# --------------------------------------------------
# 6. Record batch metadata in PostgreSQL
# --------------------------------------------------

def record_batch_metadata(
    batch_id,
    source,
    record_count,
    status,
    file_path=None,
    error_message=None,
    ingested_at=None
):
    query = """
        INSERT INTO bronze_ingestion_batches (
            batch_id,
            source,
            ingested_at,
            record_count,
            status,
            file_path,
            error_message
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (batch_id)
        DO UPDATE SET
            record_count = EXCLUDED.record_count,
            status = EXCLUDED.status,
            file_path = EXCLUDED.file_path,
            error_message = EXCLUDED.error_message;
    """

    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                query,
                (
                    batch_id,
                    source,
                    ingested_at or datetime.now(timezone.utc),
                    record_count,
                    status,
                    file_path,
                    error_message
                )
            )


# --------------------------------------------------
# 7. Process individual raw JSON file
# --------------------------------------------------

def process_file(file_path, source, stations):
    station_id = file_path.stem.split("_")[0]
    station = stations.get(station_id)

    if station is None:
        logger.error("Station %s not found in stations.yaml", station_id)
        return

    batch_id = generate_batch_id(source, file_path)
    ingested_at = datetime.now(timezone.utc)

    try:
        with file_path.open("r") as file:
            data = json.load(file)

        if source == "openaq":
            df = flatten_openaq_response(
                data,
                station_id,
                batch_id,
                ingested_at,
                sensor_id=station.get("pm25_sensor_id")
            )

            dataset_name = "measurements"

        else:
            df = flatten_open_meteo_response(
                data,
                station_id,
                batch_id,
                ingested_at
            )

            dataset_name = "weather"

        if df.empty:
            record_batch_metadata(
                batch_id=batch_id,
                source=source,
                record_count=0,
                status="empty",
                ingested_at=ingested_at
            )
            logger.warning("No records found in %s", file_path)
            return

        output_path = write_bronze_parquet(
            df,
            source,
            dataset_name,
            batch_id,
            ingested_at
        )

        record_batch_metadata(
            batch_id=batch_id,
            source=source,
            record_count=len(df),
            status="success",
            file_path=output_path,
            ingested_at=ingested_at
        )

        logger.info(
            "Processed %s | %s | %d records",
            source,
            file_path.name,
            len(df)
        )

    except Exception as exc:
        logger.exception("Failed processing %s", file_path)

        record_batch_metadata(
            batch_id=batch_id,
            source=source,
            record_count=0,
            status="failed",
            error_message=str(exc),
            ingested_at=ingested_at
        )


# --------------------------------------------------
# 8. Main CLI
# --------------------------------------------------

def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s"
    )

    stations = load_station_config()

    sources = {
        "openaq": RAW_DIR / "openaq",
        "open_meteo": RAW_DIR / "open_meteo"
    }

    for source, directory in sources.items():

        if not directory.exists():
            logger.warning("Directory not found: %s", directory)
            continue

        files = sorted(directory.rglob("*.json"))

        logger.info(
            "Found %d %s raw files",
            len(files),
            source
        )

        for file_path in files:
            process_file(file_path, source, stations)


if __name__ == "__main__":
    main()
