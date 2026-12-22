import json
import logging
import pickle
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
from fastapi import FastAPI, HTTPException

from config.logging import setup_logging
from ingestion.database import get_connection
from ml.features.inference import build_station_inference_features
from ml.serving.schemas import (
    ForecastPoint,
    PredictRequest,
    PredictResponse,
)

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]

PRODUCTION_DIR = PROJECT_ROOT / "models" / "production"
MODEL_PATH = PRODUCTION_DIR / "model.pkl"
METADATA_PATH = PRODUCTION_DIR / "metadata.json"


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

    with get_connection() as connection, connection.cursor() as cursor:
        cursor.execute(query, params or ())
        rows = cursor.fetchall()
        columns = [description[0] for description in cursor.description]

    return [
        dict(zip(columns, row))
        for row in rows
    ]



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
        try:
            _, features, timestamps = build_station_inference_features(
                request.station_id,
                request.forecast_horizon,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=404,
                detail=str(exc),
            ) from exc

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

    except Exception as exc:
        logger.exception(
            "Prediction failed for station %s",
            request.station_id,
        )

        raise HTTPException(
            status_code=500,
            detail="Prediction failed. Check application logs.",
        ) from exc