
import json
import logging
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from config.logging import setup_logging
from ingestion.database import get_connection
from ml.features.inference import build_station_inference_features

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = PROJECT_ROOT / "models" / "production"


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

    with get_connection() as conn, conn.cursor() as cursor:
        cursor.executemany(insert_query, records)


def main():
    setup_logging()
    logger.info("Starting batch PM2.5 forecasting")

    model, _metadata, model_version = load_production_model()
    logger.info("Loaded production model: %s", model_version)

    stations = get_eligible_stations()
    logger.info("Found %d eligible stations", len(stations))

    successful = 0
    skipped = 0

    for station_id in stations:
        try:

            forecast_origin, features, _ = build_station_inference_features(station_id, 24)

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
