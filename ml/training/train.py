import logging
from pathlib import Path

import mlflow
import mlflow.lightgbm
import mlflow.sklearn
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
import lightgbm as lgb
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from config.logging import setup_logging

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FEATURE_PATH = PROJECT_ROOT / "data/features/pm25_features_v1.parquet"

TRAIN_END = pd.Timestamp("2026-11-28", tz="UTC")
VALIDATION_END = pd.Timestamp("2026-12-03", tz="UTC")

EXPERIMENT_NAME = "aqi-pm25-forecasting"
FEATURE_VERSION = "v1"

# Features available from past observations and forecast calendar.
from ml.features.build_features import FEATURE_COLUMNS

FEATURE_VERSION = "v2"

HORIZONS = [1, 6, 12, 24]


def load_data():
    if not FEATURE_PATH.exists():
        raise FileNotFoundError(
            f"Feature file not found: {FEATURE_PATH}"
        )

    df = pd.read_parquet(FEATURE_PATH)

    required = {
        "forecast_origin",
        "target_pm25",
        *FEATURE_COLUMNS,
    }

    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing required feature columns: {missing}"
        )

    df["forecast_origin"] = pd.to_datetime(
        df["forecast_origin"], utc=True
    )

    df["target_pm25"] = pd.to_numeric(
        df["target_pm25"], errors="coerce"
    )

    df = df.dropna(subset=["target_pm25"]).copy()
    df["station_id"] = df["station_id"].astype("category")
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

    logger.info("Train: %d rows | %s to %s",
                len(train), train["forecast_origin"].min(),
                train["forecast_origin"].max())

    logger.info("Validation: %d rows | %s to %s",
                len(validation), validation["forecast_origin"].min(),
                validation["forecast_origin"].max())

    logger.info("Test: %d rows | %s to %s",
                len(test), test["forecast_origin"].min(),
                test["forecast_origin"].max())

    if train.empty or validation.empty or test.empty:
        raise ValueError("One or more data splits are empty.")

    logger.info("70th percentile: %s", q70)
    logger.info("85th percentile: %s", q85)

    return train, validation, test


def calculate_metrics(y_true, predictions):
    mae = mean_absolute_error(y_true, predictions)
    rmse = np.sqrt(mean_squared_error(y_true, predictions))

    return mae, rmse


def evaluate_model(model, df, split_name):
    X = df[FEATURE_COLUMNS]
    y = df["target_pm25"]

    predictions = np.clip(model.predict(X), 0, None)

    mae, rmse = calculate_metrics(y, predictions)

    logger.info(
        "%s | MAE=%.4f RMSE=%.4f",
        split_name, mae, rmse
    )

    metrics = {
        f"{split_name.lower()}_mae": mae,
        f"{split_name.lower()}_rmse": rmse,
    }

    if split_name == "TEST":
        for horizon in HORIZONS:
            mask = df["horizon"] == horizon

            if mask.sum() == 0:
                logger.warning(
                    "No test records for horizon=%d", horizon
                )
                continue

            horizon_mae = mean_absolute_error(
                y[mask],
                predictions[mask],
            )

            metrics[f"test_mae_h{horizon}"] = horizon_mae

            logger.info(
                "TEST horizon=%d | MAE=%.4f",
                horizon, horizon_mae
            )

    return metrics


def log_run(
    model,
    model_type,
    train,
    validation,
    test,
    n_estimators,
    learning_rate,
    artifact_type,
):
    mlflow.set_experiment(EXPERIMENT_NAME)

    train_start = train["forecast_origin"].min().isoformat()
    train_end = train["forecast_origin"].max().isoformat()

    with mlflow.start_run(run_name=model_type):

        mlflow.log_params({
            "model_type": model_type,
            "n_estimators": str(n_estimators),
            "learning_rate": str(learning_rate),
            "train_start": train_start,
            "train_end": train_end,
            "feature_version": FEATURE_VERSION,
        })

        val_metrics = evaluate_model(
            model, validation, "VALIDATION"
        )

        test_metrics = evaluate_model(
            model, test, "TEST"
        )

        # MLflow metric names requested for this experiment.
        metrics = {
            "val_mae": val_metrics["validation_mae"],
            "val_rmse": val_metrics["validation_rmse"],
            "test_mae": test_metrics["test_mae"],
            "test_rmse": test_metrics["test_rmse"],
        }

        for horizon in HORIZONS:
            key = f"test_mae_h{horizon}"
            if key in test_metrics:
                metrics[key] = test_metrics[key]

        mlflow.log_metrics(metrics)

        if artifact_type == "sklearn":
            mlflow.sklearn.log_model(
            model,
            artifact_path="model",
            serialization_format="cloudpickle",
            )
        elif artifact_type == "lightgbm":
            mlflow.lightgbm.log_model(
                model,
                artifact_path="model",
            )

        logger.info(
            "%s run logged to MLflow.",
            model_type
        )


def train_ridge(train, validation, test):
    numeric_cols = [c for c in FEATURE_COLUMNS if c != "station_id"]
    preprocessor = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore"), ["station_id"]),
        ("num", Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]), numeric_cols),
    ])
    model = Pipeline([
        ("prep", preprocessor),
        ("regressor", Ridge(alpha=1.0)),
    ])

    model.fit(
        train[FEATURE_COLUMNS],
        train["target_pm25"],
    )

    log_run(
        model=model,
        model_type="ridge",
        train=train,
        validation=validation,
        test=test,
        n_estimators="not_applicable",
        learning_rate="not_applicable",
        artifact_type="sklearn",
    )


def train_lightgbm(train, validation, test):
    model = LGBMRegressor(
        objective="mae",
        n_estimators=1500,
        learning_rate=0.03,
        num_leaves=31,
        colsample_bytree=0.8,
        subsample=0.8,
        random_state=42,
        verbosity=-1,
        n_jobs=-1,
    )

    model.fit(
        train[FEATURE_COLUMNS],
        train["target_pm25"],
        eval_set=[(validation[FEATURE_COLUMNS], validation["target_pm25"])],
        callbacks=[lgb.early_stopping(50, verbose=False)],
    )

    log_run(
        model=model,
        model_type="lightgbm",
        train=train,
        validation=validation,
        test=test,
        n_estimators=model.best_iteration_,
        learning_rate=0.03,
        artifact_type="lightgbm",
    )



def main():
    setup_logging()

    df = load_data()
    train, validation, test = split_data(df)

    logger.info("Training Ridge Regression...")
    train_ridge(train, validation, test)

    logger.info("Training LightGBM...")
    train_lightgbm(train, validation, test)

    logger.info("Training pipeline completed.")

if __name__ == "__main__":
    main()