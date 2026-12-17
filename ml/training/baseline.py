import logging
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error

from config.logging import setup_logging

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FEATURE_PATH = PROJECT_ROOT / "data/features/pm25_features_v1.parquet"

TRAIN_END = pd.Timestamp("2026-11-28", tz="UTC")
VALIDATION_END = pd.Timestamp("2026-12-03", tz="UTC")


def load_data():
    if not FEATURE_PATH.exists():
        raise FileNotFoundError(
            f"Feature file not found: {FEATURE_PATH}"
        )

    df = pd.read_parquet(FEATURE_PATH)

    required = {
        "forecast_origin",
        "target_pm25",
        "horizon",
        "pm25_lag_24",
    }

    missing = required - set(df.columns)

    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    df["forecast_origin"] = pd.to_datetime(
        df["forecast_origin"], utc=True
    )

    return df


def split_data(df):
    df = df.sort_values("forecast_origin").copy()

    q70 = df["forecast_origin"].quantile(0.70)
    q85 = df["forecast_origin"].quantile(0.85)

    train = df[df["forecast_origin"] < q70].copy()

    validation = df[
        (df["forecast_origin"] >= q70)
        & (df["forecast_origin"] < q85)
    ].copy()

    test = df[df["forecast_origin"] >= q85].copy()

    logger.info("Train: %d rows", len(train))
    logger.info("Validation: %d rows", len(validation))
    logger.info("Test: %d rows", len(test))

    logger.info("q70: %s | q85: %s", q70, q85)

    return train, validation, test


def calculate_metrics(df, prediction_column):
    valid = df.dropna(
        subset=["target_pm25", prediction_column]
    ).copy()

    if valid.empty:
        raise ValueError("No valid rows available for evaluation.")

    y_true = valid["target_pm25"]
    y_pred = valid[prediction_column]

    mae = mean_absolute_error(y_true, y_pred)
    rmse = np.sqrt(mean_squared_error(y_true, y_pred))

    logger.info(
        "Overall | rows=%d MAE=%.4f RMSE=%.4f",
        len(valid), mae, rmse
    )

    for horizon in [1, 6, 12, 24]:
        subset = valid[valid["horizon"] == horizon]

        if subset.empty:
            logger.warning("No rows for horizon=%d", horizon)
            continue

        horizon_mae = mean_absolute_error(
            subset["target_pm25"],
            subset[prediction_column],
        )

        logger.info(
            "Horizon=%d | rows=%d MAE=%.4f",
            horizon, len(subset), horizon_mae
        )

    return mae, rmse


def evaluate_split(df, split_name):
    # Persistence baseline: use PM2.5 from 24 hours before origin.
    evaluated = df.dropna(
        subset=["pm25_lag_24", "target_pm25"]
    ).copy()

    evaluated["predicted_pm25"] = evaluated["pm25_lag_24"]

    logger.info("===== %s BASELINE =====", split_name)

    return calculate_metrics(evaluated, "predicted_pm25")


def main():
    setup_logging()

    df = load_data()
    _train, validation, test = split_data(df)

    logger.info("===== VALIDATION BASELINE =====")
    val_mae, val_rmse = evaluate_split(
        validation, "VALIDATION"
    )

    logger.info("===== TEST BASELINE =====")
    test_mae, test_rmse = evaluate_split(
        test, "TEST"
    )

    logger.info(
        "Baseline summary | val_MAE=%.4f val_RMSE=%.4f "
        "test_MAE=%.4f test_RMSE=%.4f",
        val_mae, val_rmse, test_mae, test_rmse
    )


if __name__ == "__main__":
    main()