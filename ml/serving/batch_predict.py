
import json
import logging
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from ingestion.database import get_connection
from config.logging import setup_logging

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = PROJECT_ROOT / "models" / "production"

FEATURE_COLUMNS = [
    "horizon",
    "pm25_lag_1",
    "pm25_lag_3",
    "pm25_lag_6",
    "pm25_lag_24",
    "pm25_lag_168",
    "pm25_rolling_mean_6h",
    "pm25_rolling_mean_24h",
    "pm25_rolling_std_24h",
    "pm25_rolling_mean_7d",
    "hour_of_day",
    "day_of_week",
    "month",
    "is_weekend",
]


def load_production_model():
    model_path = MODEL_DIR / "model.pkl"
    metadata_path = MODEL_DIR / "metadata.json"

    if not model_path.exists() or not metadata_path.exists():
        raise FileNotFoundError(
            "Production model not found. Run the model promotion step first."
        )

    with open(model_path, "rb") as file:
        model = pickle.load(file)

    with open(metadata_path, "r") as file:
        metadata = json.load(file)

    model_version = (
        f"{metadata['model_type']}:{metadata['run_id'][:8]}"
    )

    return model, metadata, model_version


def get_eligible_stations():
    query = """
        SELECT DISTINCT m.station_id
        FROM gold_station_metadata AS m
        INNER JOIN gold_station_hourly_environment AS e
            ON e.station_id = m.station_id
        WHERE m.is_monitor IS TRUE
        ORDER BY m.station_id;
    """

    with get_connection() as conn:
        rows = conn.execute(query).fetchall()

    return [row[0] for row in rows]


def get_station_history(station_id):
    query = """
        SELECT hour, pm25_mean
        FROM gold_station_hourly_environment
        WHERE station_id = %s
          AND pm25_mean IS NOT NULL
        ORDER BY hour DESC
        LIMIT 200;
    """

    with get_connection() as conn:
        rows = conn.execute(query, (station_id,)).fetchall()

    if not rows:
        return None

    history = pd.DataFrame(rows, columns=["hour", "pm25_mean"])
    history["hour"] = pd.to_datetime(history["hour"], utc=True)

    history = (
        history.sort_values("hour")
        .drop_duplicates(subset=["hour"], keep="last")
        .set_index("hour")["pm25_mean"]
        .astype(float)
    )

    return history


def build_forecast_features(history):
    if history is None or history.empty:
        return None, None

    forecast_origin = history.index.max().floor("h")

    # Build a continuous hourly series without interpolating missing values.
    hourly_index = pd.date_range(
        start=history.index.min().floor("h"),
        end=forecast_origin,
        freq="h",
    )
    hourly = history.reindex(hourly_index)

    # The 168-hour lag needs at least 169 hourly positions.
    if len(hourly) < 169:
        return None, None

    features_at_origin = {
        "pm25_lag_1": hourly.shift(1).iloc[-1],
        "pm25_lag_3": hourly.shift(3).iloc[-1],
        "pm25_lag_6": hourly.shift(6).iloc[-1],
        "pm25_lag_24": hourly.shift(24).iloc[-1],
        "pm25_lag_168": hourly.shift(168).iloc[-1],
        "pm25_rolling_mean_6h": hourly.rolling(6).mean().iloc[-1],
        "pm25_rolling_mean_24h": hourly.rolling(24).mean().iloc[-1],
        "pm25_rolling_std_24h": hourly.rolling(24).std().iloc[-1],
        "pm25_rolling_mean_7d": hourly.rolling(168).mean().iloc[-1],
    }

    rows = []

    for horizon in range(1, 25):
        target_timestamp = forecast_origin + pd.Timedelta(hours=horizon)

        row = {
            **features_at_origin,
            "horizon": horizon,
            "hour_of_day": target_timestamp.hour,
            "day_of_week": target_timestamp.dayofweek,
            "month": target_timestamp.month,
            "is_weekend": int(target_timestamp.dayofweek >= 5),
        }
        rows.append(row)

    features = pd.DataFrame(rows, columns=FEATURE_COLUMNS)

    return forecast_origin, features


def save_forecasts(
    station_id,
    forecast_origin,
    features,
    model,
    model_version,
):
    predictions = np.maximum(model.predict(features), 0)

    insert_query = """
        INSERT INTO gold_pm25_forecasts (
            station_id,
            forecast_origin,
            target_timestamp,
            horizon,
            predicted_pm25,
            model_version
        )
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (station_id, forecast_origin, horizon)
        DO UPDATE SET
            target_timestamp = EXCLUDED.target_timestamp,
            predicted_pm25 = EXCLUDED.predicted_pm25,
            model_version = EXCLUDED.model_version;
    """

    records = []

    for horizon, prediction in enumerate(predictions, start=1):
        target_timestamp = forecast_origin + pd.Timedelta(hours=horizon)

        records.append(
            (
                station_id,
                forecast_origin.to_pydatetime(),
                target_timestamp.to_pydatetime(),
                horizon,
                float(prediction),
                model_version,
            )
        )

    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.executemany(insert_query, records)


def main():
    setup_logging()
    logger.info("Starting batch PM2.5 forecasting")

    model, metadata, model_version = load_production_model()
    logger.info("Loaded production model: %s", model_version)

    stations = get_eligible_stations()
    logger.info("Found %d eligible stations", len(stations))

    successful = 0
    skipped = 0

    for station_id in stations:
        try:
            history = get_station_history(station_id)

            forecast_origin, features = build_forecast_features(history)

            if features is None:
                logger.warning(
                    "Skipping station %s: insufficient hourly history",
                    station_id,
                )
                skipped += 1
                continue

            save_forecasts(
                station_id,
                forecast_origin,
                features,
                model,
                model_version,
            )

            successful += 1
            logger.info("Saved 24 forecasts for station %s", station_id)

        except Exception:
            logger.exception("Forecast failed for station %s", station_id)
            skipped += 1

    logger.info(
        "Batch forecasting finished. Successful stations: %d; skipped: %d",
        successful,
        skipped,
    )


if __name__ == "__main__":
    main()
