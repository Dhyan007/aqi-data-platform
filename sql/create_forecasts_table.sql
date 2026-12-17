
CREATE TABLE IF NOT EXISTS gold_pm25_forecasts (
    station_id BIGINT NOT NULL,
    forecast_origin TIMESTAMPTZ NOT NULL,
    target_timestamp TIMESTAMPTZ NOT NULL,
    horizon INTEGER NOT NULL CHECK (horizon BETWEEN 1 AND 24),
    predicted_pm25 DOUBLE PRECISION NOT NULL,
    model_version TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (station_id, forecast_origin, horizon)
);

CREATE INDEX IF NOT EXISTS idx_gold_pm25_forecasts_target
ON gold_pm25_forecasts (station_id, target_timestamp);
