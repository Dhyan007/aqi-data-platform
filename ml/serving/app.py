import json
import logging
import pickle

from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from fastapi import FastAPI, HTTPException

from config.logging import setup_logging
from ingestion.database import get_connection

from ml.serving.schemas import (
    PredictRequest,
    PredictResponse,
    ForecastPoint,
)


logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]

PRODUCTION_DIR = PROJECT_ROOT / "models" / "production"
MODEL_PATH = PRODUCTION_DIR / "model.pkl"
METADATA_PATH = PRODUCTION_DIR / "metadata.json"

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
    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Production model not found: {MODEL_PATH}"
        )

    if not METADATA_PATH.exists():
        raise FileNotFoundError(
            f"Production metadata not found: {METADATA_PATH}"
        )

    with open(MODEL_PATH, "rb") as file:
        model = pickle.load(file)

    with open(METADATA_PATH, "r") as file:
        metadata = json.load(file)

    return model, metadata


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()

    logger.info("Loading AQI production model...")

    try:
        app.state.model, app.state.metadata = load_production_model()
        app.state.model_loaded = True

        logger.info(
            "Loaded %s model | run_id=%s",
            app.state.metadata.get("model_type"),
            app.state.metadata.get("run_id"),
        )

    except Exception:
        logger.exception("Failed to load production model.")
        app.state.model_loaded = False
        raise

    yield


app = FastAPI(
    title="AQI PM2.5 Forecasting API",
    description="Station-level hourly PM2.5 forecasting service.",
    version="1.0.0",
    lifespan=lifespan,
)


def execute_query(query, params=None):
    """Execute a PostgreSQL query and return dictionaries."""

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, params or ())
            rows = cursor.fetchall()
            columns = [description[0] for description in cursor.description]

    return [
        dict(zip(columns, row))
        for row in rows
    ]


def get_station_history(station_id):
    """Fetch recent hourly PM2.5 history for one station."""

    query = """
        SELECT
            station_id,
            hour,
            pm25_mean
        FROM gold_station_hourly_environment
        WHERE station_id = %s
          AND pm25_mean IS NOT NULL
        ORDER BY hour DESC
        LIMIT 200
    """

    rows = execute_query(query, (station_id,))

    if not rows:
        raise HTTPException(
            status_code=404,
            detail=f"No PM2.5 history found for station {station_id}.",
        )

    history = pd.DataFrame(rows)

    history["hour"] = pd.to_datetime(
        history["hour"], utc=True
    )

    history["pm25_mean"] = pd.to_numeric(
        history["pm25_mean"], errors="coerce"
    )

    history = (
        history.dropna(subset=["pm25_mean"])
        .drop_duplicates(subset=["hour"], keep="last")
        .sort_values("hour")
        .set_index("hour")
    )

    if history.empty:
        raise HTTPException(
            status_code=404,
            detail="Station has no usable PM2.5 observations.",
        )

    return history["pm25_mean"]


def build_forecast_features(history, forecast_horizon):
    """Reproduce the training-time historical and calendar features."""

    history = history.sort_index()

    forecast_origin = history.index.max()

    # Create a continuous hourly index without interpolating missing values.
    hourly_index = pd.date_range(
        start=history.index.min(),
        end=forecast_origin,
        freq="h",
        tz="UTC",
    )

    series = history.reindex(hourly_index)

    if len(series) < 169:
        raise HTTPException(
            status_code=422,
            detail=(
                "Insufficient history. At least 169 hourly positions "
                "are required to calculate the 168-hour lag."
            ),
        )

    # Historical features must be calculated only at forecast origin.
    historical_features = {
        "pm25_lag_1": series.shift(1).iloc[-1],
        "pm25_lag_3": series.shift(3).iloc[-1],
        "pm25_lag_6": series.shift(6).iloc[-1],
        "pm25_lag_24": series.shift(24).iloc[-1],
        "pm25_lag_168": series.shift(168).iloc[-1],
        "pm25_rolling_mean_6h": (
            series.rolling(6, min_periods=6).mean().iloc[-1]
        ),
        "pm25_rolling_mean_24h": (
            series.rolling(24, min_periods=24).mean().iloc[-1]
        ),
        "pm25_rolling_std_24h": (
            series.rolling(24, min_periods=24).std().iloc[-1]
        ),
        "pm25_rolling_mean_7d": (
            series.rolling(168, min_periods=168).mean().iloc[-1]
        ),
    }

    feature_rows = []
    timestamps = []

    for horizon in range(1, forecast_horizon + 1):
        target_timestamp = forecast_origin + timedelta(hours=horizon)

        row = {
            "horizon": horizon,
            **historical_features,
            "hour_of_day": target_timestamp.hour,
            "day_of_week": target_timestamp.dayofweek,
            "month": target_timestamp.month,
            "is_weekend": int(target_timestamp.dayofweek >= 5),
        }

        feature_rows.append(row)
        timestamps.append(target_timestamp)

    features = pd.DataFrame(
        feature_rows,
        columns=FEATURE_COLUMNS,
    )

    return features, timestamps


@app.get("/health")
def health():
    return {
        "status": "ok",
        "model_loaded": getattr(app.state, "model_loaded", False),
    }


@app.get("/model-info")
def model_info():
    if not getattr(app.state, "model_loaded", False):
        raise HTTPException(
            status_code=503,
            detail="Production model is not loaded.",
        )

    metadata = app.state.metadata

    return {
        "model_type": metadata.get("model_type"),
        "run_id": metadata.get("run_id"),
        "test_mae": metadata.get("test_mae"),
        "test_rmse": metadata.get("test_rmse"),
        "promoted_at": metadata.get("promoted_at"),
    }


@app.get("/stations")
def stations():
    query = """
        SELECT
            station_id,
            station_name,
            locality,
            country_name,
            latitude,
            longitude,
            is_monitor
        FROM gold_station_metadata
        ORDER BY station_name
    """

    try:
        return execute_query(query)
    except Exception:
        logger.exception("Could not retrieve station metadata.")
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve stations.",
        )


@app.post("/predict", response_model=PredictResponse)
def predict(request: PredictRequest):
    if not getattr(app.state, "model_loaded", False):
        raise HTTPException(
            status_code=503,
            detail="Production model is not loaded.",
        )

    try:
        history = get_station_history(request.station_id)

        features, timestamps = build_forecast_features(
            history,
            request.forecast_horizon,
        )

        # The model receives exactly the training feature columns.
        predictions = app.state.model.predict(features)

        predictions = np.maximum(
            np.asarray(predictions, dtype=float),
            0.0,
        )

        forecast = [
            ForecastPoint(
                timestamp=timestamp.to_pydatetime(),
                horizon=horizon,
                predicted_pm25=float(prediction),
            )
            for horizon, (timestamp, prediction) in enumerate(
                zip(timestamps, predictions),
                start=1,
            )
        ]

        metadata = app.state.metadata

        model_version = (
            f"{metadata.get('model_type', 'unknown')}:"
            f"{str(metadata.get('run_id', 'unknown'))[:8]}"
        )

        return PredictResponse(
            station_id=request.station_id,
            model_version=model_version,
            forecast=forecast,
        )

    except HTTPException:
        raise

    except Exception:
        logger.exception(
            "Prediction failed for station %s",
            request.station_id,
        )

        raise HTTPException(
            status_code=500,
            detail="Prediction failed. Check application logs.",
        )