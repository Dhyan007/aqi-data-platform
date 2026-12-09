
CREATE TABLE IF NOT EXISTS silver_air_quality_measurements (
    station_id BIGINT NOT NULL,
    sensor_id BIGINT NOT NULL,
    pollutant TEXT NOT NULL,
    value DOUBLE PRECISION,
    unit TEXT,
    observed_at TIMESTAMPTZ NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL,
    quality_flag TEXT NOT NULL,
    PRIMARY KEY (sensor_id, observed_at)
);

CREATE TABLE IF NOT EXISTS silver_weather_observations (
    station_id BIGINT NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL,
    temperature_2m DOUBLE PRECISION,
    relative_humidity_2m DOUBLE PRECISION,
    wind_speed_10m DOUBLE PRECISION,
    wind_direction_10m DOUBLE PRECISION,
    precipitation DOUBLE PRECISION,
    surface_pressure DOUBLE PRECISION,
    ingested_at TIMESTAMPTZ NOT NULL,
    quality_flag TEXT NOT NULL,
    PRIMARY KEY (station_id, observed_at)
);
