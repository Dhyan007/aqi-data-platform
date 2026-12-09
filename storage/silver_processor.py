
import logging
from pathlib import Path

import pandas as pd

from ingestion.database import get_connection

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BRONZE_DIR = PROJECT_ROOT / "data" / "bronze"

AIR_QUALITY_DIR = BRONZE_DIR / "openaq" / "measurements"
WEATHER_DIR = BRONZE_DIR / "open_meteo" / "weather"

WEATHER_METRICS = [
    "temperature_2m",
    "relative_humidity_2m",
    "wind_speed_10m",
    "wind_direction_10m",
    "precipitation",
    "surface_pressure",
]

AIR_QUALITY_UPSERT = """
    INSERT INTO silver_air_quality_measurements (
        station_id,
        sensor_id,
        pollutant,
        value,
        unit,
        observed_at,
        ingested_at,
        quality_flag
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    ON CONFLICT (sensor_id, observed_at)
    DO UPDATE SET
        station_id = EXCLUDED.station_id,
        pollutant = EXCLUDED.pollutant,
        value = EXCLUDED.value,
        unit = EXCLUDED.unit,
        ingested_at = EXCLUDED.ingested_at,
        quality_flag = EXCLUDED.quality_flag
    WHERE EXCLUDED.ingested_at >=
          silver_air_quality_measurements.ingested_at;
"""

WEATHER_UPSERT = """
    INSERT INTO silver_weather_observations (
        station_id,
        observed_at,
        temperature_2m,
        relative_humidity_2m,
        wind_speed_10m,
        wind_direction_10m,
        precipitation,
        surface_pressure,
        ingested_at,
        quality_flag
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    ON CONFLICT (station_id, observed_at)
    DO UPDATE SET
        temperature_2m = EXCLUDED.temperature_2m,
        relative_humidity_2m = EXCLUDED.relative_humidity_2m,
        wind_speed_10m = EXCLUDED.wind_speed_10m,
        wind_direction_10m = EXCLUDED.wind_direction_10m,
        precipitation = EXCLUDED.precipitation,
        surface_pressure = EXCLUDED.surface_pressure,
        ingested_at = EXCLUDED.ingested_at,
        quality_flag = EXCLUDED.quality_flag
    WHERE EXCLUDED.ingested_at >=
          silver_weather_observations.ingested_at;
"""


# --------------------------------------------------
# Read Bronze Parquet files
# --------------------------------------------------

def read_bronze_files(directory):
    files = sorted(directory.rglob("*.parquet"))

    if not files:
        logger.warning("No Parquet files found in %s", directory)
        return pd.DataFrame()

    frames = []

    for file_path in files:
        try:
            df = pd.read_parquet(file_path)
            if not df.empty:
                frames.append(df)
            logger.info("Read %s (%d rows)", file_path, len(df))

        except Exception:
            logger.exception("Could not read %s", file_path)

    if not frames:
        return pd.DataFrame()

    return pd.concat(frames, ignore_index=True)


# --------------------------------------------------
# Clean and flag air quality
# --------------------------------------------------

def clean_air_quality(df):
    if df.empty:
        return df

    required = [
        "station_id",
        "sensor_id",
        "parameter",
        "value",
        "datetime_from_utc",
        "ingested_at",
    ]

    missing = [column for column in required if column not in df.columns]
    if missing:
        raise ValueError(
            f"OpenAQ Bronze data is missing columns: {missing}"
        )

    df = df.copy()

    df["station_id"] = pd.to_numeric(
        df["station_id"], errors="coerce"
    )
    df["sensor_id"] = pd.to_numeric(
        df["sensor_id"], errors="coerce"
    )
    df["value"] = pd.to_numeric(
        df["value"], errors="coerce"
    )

    df["observed_at"] = pd.to_datetime(
        df["datetime_from_utc"], utc=True, errors="coerce"
    )
    df["ingested_at"] = pd.to_datetime(
        df["ingested_at"], utc=True, errors="coerce"
    )

    # The Silver table requires valid primary-key fields.
    before = len(df)
    df = df.dropna(
        subset=["station_id", "sensor_id", "observed_at", "ingested_at"]
    ).copy()

    logger.info(
        "Dropped %d OpenAQ rows with invalid primary-key/timestamp fields",
        before - len(df)
    )

    df["station_id"] = df["station_id"].astype("int64")
    df["sensor_id"] = df["sensor_id"].astype("int64")

    df["pollutant"] = df["parameter"].fillna("unknown").astype(str)
    df["unit"] = df["unit"].where(df["unit"].notna(), None)

    df["quality_flag"] = "valid"
    df.loc[df["value"].isna(), "quality_flag"] = "missing_value"
    df.loc[df["value"] < 0, "quality_flag"] = "negative_value"
    df.loc[df["value"] > 1500, "quality_flag"] = "extreme_outlier"

    # Keep the latest ingestion for each sensor and observation time.
    df = df.sort_values("ingested_at")
    df = df.drop_duplicates(
        subset=["sensor_id", "observed_at"],
        keep="last"
    )

    return df[
        [
            "station_id",
            "sensor_id",
            "pollutant",
            "value",
            "unit",
            "observed_at",
            "ingested_at",
            "quality_flag",
        ]
    ]


# --------------------------------------------------
# Clean and flag weather
# --------------------------------------------------

def clean_weather(df):
    if df.empty:
        return df

    # Bronze writer currently names this datetime_utc.
    # Also support "time" for older or alternate Parquet files.
    if "datetime_utc" in df.columns:
        timestamp_column = "datetime_utc"
    elif "time" in df.columns:
        timestamp_column = "time"
    else:
        raise ValueError(
            "Weather Bronze data has neither datetime_utc nor time"
        )

    required = ["station_id", "ingested_at", *WEATHER_METRICS]
    missing = [column for column in required if column not in df.columns]

    if missing:
        raise ValueError(
            f"Open-Meteo Bronze data is missing columns: {missing}"
        )

    df = df.copy()

    df["station_id"] = pd.to_numeric(
        df["station_id"], errors="coerce"
    )

    df["observed_at"] = pd.to_datetime(
        df[timestamp_column], utc=True, errors="coerce"
    )
    df["ingested_at"] = pd.to_datetime(
        df["ingested_at"], utc=True, errors="coerce"
    )

    for metric in WEATHER_METRICS:
        df[metric] = pd.to_numeric(df[metric], errors="coerce")

    before = len(df)
    df = df.dropna(
        subset=["station_id", "observed_at", "ingested_at"]
    ).copy()

    logger.info(
        "Dropped %d weather rows with invalid keys/timestamps",
        before - len(df)
    )

    df["station_id"] = df["station_id"].astype("int64")

    # Missing only when every weather metric is null.
    all_metrics_missing = df[WEATHER_METRICS].isna().all(axis=1)

    df["quality_flag"] = "valid"
    df.loc[all_metrics_missing, "quality_flag"] = "missing_value"

    # Keep the latest ingestion for each station and observation time.
    df = df.sort_values("ingested_at")
    df = df.drop_duplicates(
        subset=["station_id", "observed_at"],
        keep="last"
    )

    return df[
        [
            "station_id",
            "observed_at",
            *WEATHER_METRICS,
            "ingested_at",
            "quality_flag",
        ]
    ]


# --------------------------------------------------
# Convert DataFrame to database records
# --------------------------------------------------

def dataframe_records(df, columns):
    records = []

    for row in df[columns].itertuples(index=False, name=None):
        records.append(
            tuple(None if pd.isna(value) else value for value in row)
        )

    return records


# --------------------------------------------------
# Upsert air quality into PostgreSQL
# --------------------------------------------------

def upsert_air_quality(df, batch_size=1000):
    if df.empty:
        logger.info("No air quality rows to load.")
        return 0

    columns = [
        "station_id",
        "sensor_id",
        "pollutant",
        "value",
        "unit",
        "observed_at",
        "ingested_at",
        "quality_flag",
    ]

    records = dataframe_records(df, columns)

    with get_connection() as conn:
        with conn.cursor() as cursor:
            for start in range(0, len(records), batch_size):
                cursor.executemany(
                    AIR_QUALITY_UPSERT,
                    records[start:start + batch_size]
                )

    logger.info("Upserted %d air quality rows.", len(records))
    return len(records)


# --------------------------------------------------
# Upsert weather into PostgreSQL
# --------------------------------------------------

def upsert_weather(df, batch_size=1000):
    if df.empty:
        logger.info("No weather rows to load.")
        return 0

    columns = [
        "station_id",
        "observed_at",
        *WEATHER_METRICS,
        "ingested_at",
        "quality_flag",
    ]

    records = dataframe_records(df, columns)

    with get_connection() as conn:
        with conn.cursor() as cursor:
            for start in range(0, len(records), batch_size):
                cursor.executemany(
                    WEATHER_UPSERT,
                    records[start:start + batch_size]
                )

    logger.info("Upserted %d weather rows.", len(records))
    return len(records)


# --------------------------------------------------
# Main
# --------------------------------------------------

def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s"
    )

    logger.info("Starting Silver processing.")

    # Air quality
    air_bronze = read_bronze_files(AIR_QUALITY_DIR)
    air_silver = clean_air_quality(air_bronze)
    air_count = upsert_air_quality(air_silver)

    # Weather
    weather_bronze = read_bronze_files(WEATHER_DIR)
    weather_silver = clean_weather(weather_bronze)
    weather_count = upsert_weather(weather_silver)

    logger.info(
        "Silver processing complete. Air quality: %d rows; Weather: %d rows.",
        air_count,
        weather_count
    )


if __name__ == "__main__":
    main()
