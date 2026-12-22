from __future__ import annotations

import numpy as np
import pandas as pd

from ingestion.database import get_connection
from ml.features.build_features import FEATURE_COLUMNS, build_origin_features


def build_station_inference_features(
    station_id: int,
    forecast_horizon: int = 24,
) -> tuple[pd.Timestamp, pd.DataFrame, list[pd.Timestamp]]:
    """Build v2 inference features for one station using the exact training logic."""
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT latitude, longitude FROM gold_station_metadata WHERE station_id = %s;",
            (station_id,),
        )
        meta_row = cur.fetchone()
        if not meta_row:
            raise ValueError(f"Station {station_id} not found in gold_station_metadata.")
        lat, lon = float(meta_row[0]), float(meta_row[1])

        cur.execute(
            """
            SELECT hour, pm25_mean
            FROM gold_station_hourly_environment
            WHERE station_id = %s AND pm25_mean IS NOT NULL
            ORDER BY hour DESC
            LIMIT 200;
            """,
            (station_id,),
        )
        pm_rows = cur.fetchall()
        if not pm_rows:
            raise ValueError(f"No PM2.5 history found for station {station_id}.")

        pm_df = pd.DataFrame(pm_rows, columns=["hour", "pm25_mean"])
        pm_df["hour"] = pd.to_datetime(pm_df["hour"], utc=True)
        pm_df["pm25_mean"] = pd.to_numeric(pm_df["pm25_mean"], errors="coerce")
        pm_df = pm_df.dropna(subset=["pm25_mean"]).drop_duplicates("hour", keep="last").sort_values("hour")

        forecast_origin = pm_df["hour"].max().floor("h")
        start_hour = pm_df["hour"].min().floor("h")
        end_target = forecast_origin + pd.Timedelta(hours=forecast_horizon)

        cur.execute(
            """
            SELECT hour, temperature, relative_humidity, wind_speed,
                   wind_direction, precipitation, surface_pressure
            FROM gold_station_hourly_weather
            WHERE station_id = %s AND hour >= %s AND hour <= %s
            ORDER BY hour;
            """,
            (station_id, forecast_origin - pd.Timedelta(hours=48), end_target),
        )
        w_rows = cur.fetchall()

    full_pm_idx = pd.date_range(start_hour, forecast_origin, freq="h", tz="UTC", name="hour")
    station_grid = pm_df.set_index("hour").reindex(full_pm_idx)
    station_grid["station_id"] = station_id

    if len(station_grid) < 169:
        raise ValueError(f"Insufficient hourly history ({len(station_grid)} < 169) for station {station_id}.")

    origin_df = build_origin_features(station_grid)
    latest_origin = origin_df.iloc[-1]

    weather_cols = [
        "temperature", "relative_humidity", "wind_speed",
        "wind_direction", "precipitation", "surface_pressure",
    ]
    w_idx = pd.date_range(forecast_origin - pd.Timedelta(hours=48), end_target, freq="h", tz="UTC", name="hour")
    if w_rows:
        w_df = pd.DataFrame(w_rows, columns=["hour", *weather_cols])
        w_df["hour"] = pd.to_datetime(w_df["hour"], utc=True)
        w_df = w_df.drop_duplicates("hour", keep="last").set_index("hour").reindex(w_idx).ffill().bfill()
    else:
        w_df = pd.DataFrame(np.nan, index=w_idx, columns=weather_cols)

    rows = []
    timestamps = []
    for horizon in range(1, forecast_horizon + 1):
        ts = forecast_origin + pd.Timedelta(hours=horizon)
        w = w_df.loc[ts]
        wind_rad = np.deg2rad(float(w["wind_direction"]))
        rows.append({
            "station_id": station_id,
            "latitude": lat,
            "longitude": lon,
            "horizon": horizon,
            "pm25_current": float(latest_origin["pm25_current"]),
            "pm25_lag_1": float(latest_origin["pm25_lag_1"]),
            "pm25_lag_3": float(latest_origin["pm25_lag_3"]),
            "pm25_lag_6": float(latest_origin["pm25_lag_6"]),
            "pm25_lag_24": float(latest_origin["pm25_lag_24"]),
            "pm25_lag_168": float(latest_origin["pm25_lag_168"]),
            "pm25_rolling_mean_6h": float(latest_origin["pm25_rolling_mean_6h"]),
            "pm25_rolling_mean_24h": float(latest_origin["pm25_rolling_mean_24h"]),
            "pm25_rolling_std_24h": float(latest_origin["pm25_rolling_std_24h"]),
            "pm25_rolling_mean_7d": float(latest_origin["pm25_rolling_mean_7d"]),
            "pm25_diff_1_3": float(latest_origin["pm25_diff_1_3"]),
            "pm25_diff_1_6": float(latest_origin["pm25_diff_1_6"]),
            "pm25_diff_1_24": float(latest_origin["pm25_diff_1_24"]),
            "pm25_ratio_24h": float(latest_origin["pm25_ratio_24h"]),
            "hour_of_day": ts.hour,
            "hour_sin": float(np.sin(2 * np.pi * ts.hour / 24.0)),
            "hour_cos": float(np.cos(2 * np.pi * ts.hour / 24.0)),
            "day_of_week": ts.day_of_week,
            "month": ts.month,
            "is_weekend": int(ts.day_of_week >= 5),
            "temperature": float(w["temperature"]),
            "relative_humidity": float(w["relative_humidity"]),
            "wind_speed": float(w["wind_speed"]),
            "wind_direction": float(w["wind_direction"]),
            "wind_u": float(w["wind_speed"]) * float(np.cos(wind_rad)),
            "wind_v": float(w["wind_speed"]) * float(np.sin(wind_rad)),
            "precipitation": float(w["precipitation"]),
            "surface_pressure": float(w["surface_pressure"]),
        })
        timestamps.append(ts)

    features = pd.DataFrame(rows, columns=FEATURE_COLUMNS)
    features["station_id"] = features["station_id"].astype("category")
    return forecast_origin, features, timestamps