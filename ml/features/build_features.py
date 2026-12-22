from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from ingestion.database import get_connection

# --------------------------------------------------
# Configuration
# --------------------------------------------------
FEATURE_COLUMNS = [
    "station_id",
    "latitude",
    "longitude",
    "horizon",
    "pm25_current",
    "pm25_lag_1",
    "pm25_lag_3",
    "pm25_lag_6",
    "pm25_lag_24",
    "pm25_lag_168",
    "pm25_rolling_mean_6h",
    "pm25_rolling_mean_24h",
    "pm25_rolling_std_24h",
    "pm25_rolling_mean_7d",
    "pm25_diff_1_3",
    "pm25_diff_1_6",
    "pm25_diff_1_24",
    "pm25_ratio_24h",
    "hour_of_day",
    "hour_sin",
    "hour_cos",
    "day_of_week",
    "month",
    "is_weekend",
    "temperature",
    "relative_humidity",
    "wind_speed",
    "wind_direction",
    "wind_u",
    "wind_v",
    "precipitation",
    "surface_pressure",
]
PROJECT_ROOT = Path(__file__).resolve().parents[2]

OUTPUT_PATH = (
    PROJECT_ROOT / "data" / "features" / "pm25_features_v1.parquet"
)

SOURCE_TABLE = "gold_station_hourly_environment"

HORIZONS = range(1, 25)

LAG_HOURS = [1, 3, 6, 24, 168]

WEATHER_COLUMNS = {
    "temperature": ["temperature_2m", "temperature"],
    "relative_humidity": [
        "relative_humidity_2m",
        "relative_humidity",
    ],
    "wind_speed": ["wind_speed_10m", "wind_speed"],
    "wind_direction": ["wind_direction_10m", "wind_direction"],
    "precipitation": ["precipitation"],
    "surface_pressure": ["surface_pressure"],
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

logger = logging.getLogger(__name__)


# --------------------------------------------------
# 1. Load Gold data from PostgreSQL
# --------------------------------------------------

def load_gold_data() -> pd.DataFrame:
    """
    Load station-level hourly PM2.5 and weather data
    from the Gold environment table.
    """

    query = f"""
        SELECT e.*, m.latitude, m.longitude
        FROM {SOURCE_TABLE} AS e
        LEFT JOIN gold_station_metadata AS m
        ON e.station_id = m.station_id
        ORDER BY e.station_id, e.hour;
    """

    with get_connection() as conn, conn.cursor() as cursor:
        cursor.execute(query)

        rows = cursor.fetchall()
        columns = [
            description.name
            for description in cursor.description
        ]

    if not rows:
        raise ValueError(
            f"No records found in {SOURCE_TABLE}."
        )

    df = pd.DataFrame(rows, columns=columns)

    required_columns = {
        "station_id",
        "hour",
        "pm25_mean",
    }

    missing = required_columns - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing required Gold columns: {sorted(missing)}"
        )

    # Parse timestamps as UTC.
    df["hour"] = pd.to_datetime(
        df["hour"],
        utc=True,
        errors="coerce",
    )

    df["station_id"] = pd.to_numeric(
        df["station_id"],
        errors="coerce",
    )

    df["pm25_mean"] = pd.to_numeric(
        df["pm25_mean"],
        errors="coerce",
    )

    df = df.dropna(
        subset=["station_id", "hour"]
    ).copy()

    df["station_id"] = df["station_id"].astype("int64")

    # Resolve Gold weather column names.
    for output_column, candidates in WEATHER_COLUMNS.items():
        source_column = next(
            (
                column
                for column in candidates
                if column in df.columns
            ),
            None,
        )

        if source_column is None:
            logger.warning(
                "Weather column for '%s' not found. "
                "Filling with NaN.",
                output_column,
            )
            df[output_column] = np.nan
        else:
            df[output_column] = pd.to_numeric(
                df[source_column],
                errors="coerce",
            )

    df = df.sort_values(
        ["station_id", "hour"]
    ).reset_index(drop=True)

    # Gold should contain one row per station/hour.
    duplicates = df.duplicated(
        subset=["station_id", "hour"],
        keep=False,
    )

    if duplicates.any():
        raise ValueError(
            "Duplicate station/hour records found in Gold data. "
            "Fix the Gold model before feature engineering."
        )

    logger.info(
        "Loaded %s Gold rows from %s stations.",
        len(df),
        df["station_id"].nunique(),
    )

    return df


# --------------------------------------------------
# 2. Reindex each station to a continuous UTC grid
# --------------------------------------------------

def reindex_station(
    station_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Create a continuous hourly UTC index.

    Missing measurements remain NaN.
    No interpolation or forward filling is performed.
    """

    station_id = int(
        station_df["station_id"].iloc[0]
    )
    lat = float(station_df["latitude"].dropna().iloc[0])
    lon = float(station_df["longitude"].dropna().iloc[0])

    station_df = station_df.copy()

    station_df = station_df.set_index("hour").sort_index()

    full_index = pd.date_range(
        start=station_df.index.min(),
        end=station_df.index.max(),
        freq="h",
        tz="UTC",
        name="hour",
    )

    station_df = station_df.reindex(full_index)

    station_df["station_id"] = station_id
    station_df["latitude"] = lat
    station_df["longitude"] = lon

    return station_df


# --------------------------------------------------
# 3. Compute origin-time PM2.5 features
# --------------------------------------------------

def build_origin_features(
    station_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Calculate features using only PM2.5 values
    available at or before each forecast origin.
    """

    df = station_df.copy()

    pm25 = df["pm25_mean"].ffill(limit=2)
    past_mean = df["pm25_mean"].expanding(min_periods=1).mean()

    # Rolling features (with past-only fallback)
    df["pm25_rolling_mean_6h"] = pm25.rolling(6, min_periods=1).mean().fillna(past_mean)
    df["pm25_rolling_mean_24h"] = pm25.rolling(24, min_periods=1).mean().fillna(past_mean)
    df["pm25_rolling_std_24h"] = pm25.rolling(24, min_periods=2).std().fillna(0.0)
    df["pm25_rolling_mean_7d"] = pm25.rolling(168, min_periods=1).mean().fillna(past_mean)

    # Lag features (each falls back to its matching window mean)
    df["pm25_lag_1"] = pm25.shift(1).fillna(df["pm25_rolling_mean_6h"])
    df["pm25_lag_3"] = pm25.shift(3).fillna(df["pm25_rolling_mean_6h"])
    df["pm25_lag_6"] = pm25.shift(6).fillna(df["pm25_rolling_mean_6h"])
    df["pm25_lag_24"] = pm25.shift(24).fillna(df["pm25_rolling_mean_24h"])
    df["pm25_lag_168"] = pm25.shift(168).fillna(df["pm25_rolling_mean_7d"])

    df["pm25_current"] = pm25.fillna(past_mean)
    df["pm25_diff_1_3"] = df["pm25_current"] - df["pm25_lag_3"]
    df["pm25_diff_1_6"] = df["pm25_current"] - df["pm25_lag_6"]
    df["pm25_diff_1_24"] = df["pm25_current"] - df["pm25_lag_24"]
    df["pm25_ratio_24h"] = df["pm25_current"] / (df["pm25_rolling_mean_24h"] + 1.0)
    return df


# --------------------------------------------------
# 4. Expand forecast origins into 24 horizons
# --------------------------------------------------

def expand_forecast_horizons(
    station_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Generate one training row per forecast origin
    and horizon (1 through 24).
    """

    origin_df = build_origin_features(station_df)

    pm25_lookup = station_df["pm25_mean"]

    weather_lookup = station_df[
        [
            "temperature",
            "relative_humidity",
            "wind_speed",
            "wind_direction",
            "precipitation",
            "surface_pressure",
        ]
    ]

    origin_times = origin_df.index

    # Keep origin-time features separate from future labels.
    origin_feature_columns = [
        "pm25_current",
        *[f"pm25_lag_{lag}" for lag in LAG_HOURS],
        "pm25_rolling_mean_6h",
        "pm25_rolling_mean_24h",
        "pm25_rolling_std_24h",
        "pm25_rolling_mean_7d",
        "pm25_diff_1_3",
        "pm25_diff_1_6",
        "pm25_diff_1_24",
        "pm25_ratio_24h",
    ]

    base = origin_df[origin_feature_columns].copy()

    base["station_id"] = int(
        origin_df["station_id"].iloc[0]
    )
    base["latitude"] = float(origin_df["latitude"].iloc[0])
    base["longitude"] = float(origin_df["longitude"].iloc[0])

    base["forecast_origin"] = origin_times

    horizon_frames = []

    for horizon in HORIZONS:

        target_times = (
            origin_times
            + pd.Timedelta(hours=horizon)
        )
        
        # Future PM2.5 is used only as the training label.
        target_pm25 = pm25_lookup.reindex(
            target_times
        ).to_numpy()

        # Weather is selected at the target timestamp.
        target_weather = weather_lookup.reindex(
            target_times
        ).reset_index(drop=True)

        frame = base.reset_index(drop=True).copy()

        frame["horizon"] = horizon
        frame["target_timestamp"] = target_times
        frame["target_pm25"] = target_pm25

        # Calendar features from target timestamp.
        frame["hour_of_day"] = target_times.hour
        frame["day_of_week"] = target_times.dayofweek
        frame["month"] = target_times.month
        frame["is_weekend"] = (
            target_times.dayofweek >= 5
        ).astype("int8")
            
        # Target-time weather features.
        for column in weather_lookup.columns:
            frame[column] = target_weather[column].to_numpy()

        frame["hour_sin"] = np.sin(2 * np.pi * frame["hour_of_day"] / 24.0)
        frame["hour_cos"] = np.cos(2 * np.pi * frame["hour_of_day"] / 24.0)

        wind_rad = np.deg2rad(frame["wind_direction"])
        frame["wind_u"] = frame["wind_speed"] * np.cos(wind_rad)
        frame["wind_v"] = frame["wind_speed"] * np.sin(wind_rad)

        horizon_frames.append(frame)
        
    result = pd.concat(
        horizon_frames,
        ignore_index=True,
    )

    return result


# --------------------------------------------------
# 5. Build the complete feature dataset
# --------------------------------------------------

def build_features(
    gold_df: pd.DataFrame,
) -> pd.DataFrame:

    all_station_features = []

    for station_id, station_df in gold_df.groupby(
        "station_id",
        sort=True,
    ):

        logger.info(
            "Building features for station %s.",
            station_id,
        )

        station_df = reindex_station(station_df)

        station_features = expand_forecast_horizons(
            station_df
        )

        all_station_features.append(
            station_features
        )

    if not all_station_features:
        raise ValueError(
            "No station features were generated."
        )

    features = pd.concat(
        all_station_features,
        ignore_index=True,
    )

    # A training example requires a known future target.
    before = len(features)

    features = features.dropna(
        subset=["target_pm25"]
    ).copy()

    dropped = before - len(features)

    logger.info(
        "Dropped %s rows with missing target PM2.5.",
        dropped,
    )

    features["station_id"] = (
        features["station_id"].astype("int64")
    )

    features["horizon"] = (
        features["horizon"].astype("int8")
    )

    features = features.sort_values(
        [
            "station_id",
            "forecast_origin",
            "horizon",
        ]
    ).reset_index(drop=True)

    return features


# --------------------------------------------------
# 6. Save versioned Parquet feature table
# --------------------------------------------------

def save_features(
    features: pd.DataFrame,
) -> None:

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    features.to_parquet(
        OUTPUT_PATH,
        engine="pyarrow",
        index=False,
        compression="snappy",
    )

    logger.info(
        "Saved feature dataset: %s",
        OUTPUT_PATH,
    )


# --------------------------------------------------
# 7. Verify dataset
# --------------------------------------------------

def verify_features(
    features: pd.DataFrame,
) -> None:

    if features.empty:
        raise ValueError(
            "Feature dataset is empty after removing missing targets."
        )

    logger.info("=" * 55)
    logger.info("FEATURE DATASET SUMMARY")
    logger.info("=" * 55)

    logger.info(
        "Total rows: %s",
        len(features),
    )

    logger.info(
        "Number of stations: %s",
        features["station_id"].nunique(),
    )

    logger.info(
        "Forecast origins: %s to %s",
        features["forecast_origin"].min(),
        features["forecast_origin"].max(),
    )

    logger.info(
        "Target timestamps: %s to %s",
        features["target_timestamp"].min(),
        features["target_timestamp"].max(),
    )

    logger.info(
        "Horizons: %s",
        sorted(features["horizon"].unique().tolist()),
    )

    logger.info(
        "Missing target values: %s",
        features["target_pm25"].isna().sum(),
    )

    logger.info(
        "Duplicate training keys: %s",
        features.duplicated(
            [
                "station_id",
                "forecast_origin",
                "horizon",
            ]
        ).sum(),
    )

    logger.info("=" * 55)


# --------------------------------------------------
# Main
# --------------------------------------------------

def main():

    logger.info(
        "Starting PM2.5 feature engineering."
    )

    gold_df = load_gold_data()

    features = build_features(gold_df)

    verify_features(features)

    save_features(features)

    logger.info(
        "Feature engineering completed successfully."
    )


if __name__ == "__main__":
    main()