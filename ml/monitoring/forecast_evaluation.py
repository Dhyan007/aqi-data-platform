
import logging

from config.logging import setup_logging
from ingestion.database import get_connection

logger = logging.getLogger(__name__)

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS gold_forecast_performance (
    station_id BIGINT NOT NULL,
    forecast_origin TIMESTAMPTZ NOT NULL,
    target_timestamp TIMESTAMPTZ NOT NULL,
    horizon INTEGER NOT NULL,
    predicted_pm25 DOUBLE PRECISION NOT NULL,
    actual_pm25 DOUBLE PRECISION NOT NULL,
    absolute_error DOUBLE PRECISION NOT NULL,
    bias DOUBLE PRECISION NOT NULL,
    model_version TEXT NOT NULL,
    evaluated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (station_id, forecast_origin, horizon)
);

CREATE INDEX IF NOT EXISTS idx_forecast_performance_horizon
ON gold_forecast_performance (horizon);
"""

UPSERT_SQL = """
INSERT INTO gold_forecast_performance (
    station_id,
    forecast_origin,
    target_timestamp,
    horizon,
    predicted_pm25,
    actual_pm25,
    absolute_error,
    bias,
    model_version,
    evaluated_at
)
SELECT
    f.station_id,
    f.forecast_origin,
    f.target_timestamp,
    f.horizon,
    f.predicted_pm25,
    a.pm25_mean AS actual_pm25,
    ABS(f.predicted_pm25 - a.pm25_mean) AS absolute_error,
    f.predicted_pm25 - a.pm25_mean AS bias,
    f.model_version,
    CURRENT_TIMESTAMP
FROM gold_pm25_forecasts AS f
INNER JOIN gold_station_hourly_pm25 AS a
    ON a.station_id = f.station_id
   AND a.hour = f.target_timestamp
WHERE a.pm25_mean IS NOT NULL
ON CONFLICT (station_id, forecast_origin, horizon)
DO UPDATE SET
    target_timestamp = EXCLUDED.target_timestamp,
    predicted_pm25 = EXCLUDED.predicted_pm25,
    actual_pm25 = EXCLUDED.actual_pm25,
    absolute_error = EXCLUDED.absolute_error,
    bias = EXCLUDED.bias,
    model_version = EXCLUDED.model_version,
    evaluated_at = CURRENT_TIMESTAMP;
"""


def main():
    setup_logging()
    logger.info("Starting forecast evaluation")

    with get_connection() as conn:
        conn.execute(CREATE_TABLE_SQL)
        conn.execute(UPSERT_SQL)

        result = conn.execute("""
            SELECT
                COUNT(*) AS evaluated_forecasts,
                AVG(absolute_error) AS mae,
                SQRT(AVG(POWER(predicted_pm25 - actual_pm25, 2))) AS rmse,
                AVG(bias) AS mean_bias
            FROM gold_forecast_performance;
        """).fetchone()

        horizon_results = conn.execute("""
            SELECT
                horizon,
                COUNT(*) AS sample_count,
                AVG(absolute_error) AS mae,
                SQRT(AVG(POWER(predicted_pm25 - actual_pm25, 2))) AS rmse,
                AVG(bias) AS mean_bias
            FROM gold_forecast_performance
            GROUP BY horizon
            ORDER BY horizon;
        """).fetchall()

    logger.info(
        "Evaluated forecasts: %s | MAE: %s | RMSE: %s | Bias: %s",
        result[0], result[1], result[2], result[3],
    )

    for row in horizon_results:
        logger.info(
            "Horizon %s h | n=%s | MAE=%.3f | RMSE=%.3f | Bias=%.3f",
            row[0], row[1], row[2], row[3], row[4],
        )


if __name__ == "__main__":
    main()
