
CREATE TABLE IF NOT EXISTS locations (
    id BIGINT PRIMARY KEY,
    name TEXT NOT NULL,
    locality TEXT,
    timezone TEXT,
    country_code CHAR(2),
    country_name TEXT,
    provider_name TEXT,
    owner_name TEXT,
    is_mobile BOOLEAN,
    is_monitor BOOLEAN,
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    bounds DOUBLE PRECISION[],
    datetime_first TIMESTAMPTZ,
    datetime_last TIMESTAMPTZ,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);
