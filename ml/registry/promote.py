import json
import logging
import pickle
import os

from datetime import datetime, timezone
from pathlib import Path

import mlflow
import mlflow.sklearn
import mlflow.lightgbm

from config.logging import setup_logging


logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]

EXPERIMENT_NAME = "aqi-pm25-forecasting"

BASELINE_MAE = 35.2230
BASELINE_RMSE = 65.4559

MODEL_NAME = "aqi-pm25-forecaster"

PRODUCTION_DIR = PROJECT_ROOT / "models" / "production"
MODEL_PATH = PRODUCTION_DIR / "model.pkl"
METADATA_PATH = PRODUCTION_DIR / "metadata.json"


def get_candidate_runs():
    """Retrieve completed MLflow runs for the forecasting experiment."""

    runs = mlflow.search_runs(
        experiment_names=[EXPERIMENT_NAME],
        order_by=["attributes.start_time DESC"],
    )

    if runs.empty:
        raise ValueError(
            f"No MLflow runs found for experiment: {EXPERIMENT_NAME}"
        )

    required_columns = [
        "run_id",
        "status",
        "params.model_type",
        "metrics.test_mae",
        "metrics.test_rmse",
    ]

    missing = [
        column for column in required_columns
        if column not in runs.columns
    ]

    if missing:
        raise ValueError(
            f"MLflow runs are missing required fields: {missing}"
        )

    # Only consider completed runs with both evaluation metrics.
    runs = runs[runs["status"] == "FINISHED"].copy()

    runs = runs.dropna(
        subset=[
            "params.model_type",
            "metrics.test_mae",
            "metrics.test_rmse",
        ]
    )

    return runs


def evaluate_candidates(runs):
    """Apply the baseline promotion gate."""

    candidates = []

    for _, run in runs.iterrows():
        model_type = run["params.model_type"]
        test_mae = float(run["metrics.test_mae"])
        test_rmse = float(run["metrics.test_rmse"])

        passes_mae = test_mae < BASELINE_MAE
        passes_rmse = test_rmse < BASELINE_RMSE

        passes = passes_mae and passes_rmse

        logger.info(
            "%s | MAE=%.4f | RMSE=%.4f | %s",
            model_type,
            test_mae,
            test_rmse,
            "PASS" if passes else "REJECTED",
        )

        if passes:
            candidates.append({
                "run_id": run["run_id"],
                "model_type": model_type,
                "test_mae": test_mae,
                "test_rmse": test_rmse,
                "artifact_uri": run.get("artifact_uri"),
            })

    return candidates


def load_candidate_model(candidate):
    """Load the original model from its MLflow artifact."""

    model_uri = f"runs:/{candidate['run_id']}/model"

    model_type = candidate["model_type"].lower()

    if model_type == "ridge":
        return mlflow.sklearn.load_model(model_uri)

    if model_type == "lightgbm":
        return mlflow.lightgbm.load_model(model_uri)

    raise ValueError(
        f"Unsupported model type: {model_type}"
    )


def promote_model(candidate):
    """Save the selected model and its promotion metadata."""

    PRODUCTION_DIR.mkdir(parents=True, exist_ok=True)

    model = load_candidate_model(candidate)

    # Write model atomically.
    temporary_model_path = MODEL_PATH.with_suffix(".tmp")

    with open(temporary_model_path, "wb") as file:
        pickle.dump(model, file, protocol=pickle.HIGHEST_PROTOCOL)

    os.replace(temporary_model_path, MODEL_PATH)

    metadata = {
        "model_name": MODEL_NAME,
        "run_id": candidate["run_id"],
        "model_type": candidate["model_type"],
        "test_mae": candidate["test_mae"],
        "test_rmse": candidate["test_rmse"],
        "baseline_mae": BASELINE_MAE,
        "baseline_rmse": BASELINE_RMSE,
        "feature_version": "v1",
        "promoted_at": datetime.now(timezone.utc).isoformat(),
    }

    temporary_metadata_path = METADATA_PATH.with_suffix(".tmp")

    with open(temporary_metadata_path, "w") as file:
        json.dump(metadata, file, indent=4)

    os.replace(temporary_metadata_path, METADATA_PATH)

    logger.info("Production model promoted successfully.")
    logger.info("Model path: %s", MODEL_PATH)
    logger.info("Metadata path: %s", METADATA_PATH)

    return metadata


def main():
    setup_logging()

    logger.info("Starting AQI model promotion gate.")

    runs = get_candidate_runs()

    logger.info("Found %d completed candidate runs.", len(runs))

    candidates = evaluate_candidates(runs)

    if not candidates:
        logger.warning(
            "No model passed the promotion gate. "
            "Existing production model, if any, remains unchanged."
        )
        return

    # Lowest test MAE wins among models passing both thresholds.
    best_candidate = min(
        candidates,
        key=lambda candidate: candidate["test_mae"],
    )

    logger.info(
        "Selected model: %s | MAE=%.4f | RMSE=%.4f",
        best_candidate["model_type"],
        best_candidate["test_mae"],
        best_candidate["test_rmse"],
    )

    metadata = promote_model(best_candidate)

    logger.info(
        "PROMOTED: %s | run_id=%s",
        metadata["model_type"],
        metadata["run_id"],
    )


if __name__ == "__main__":
    main()