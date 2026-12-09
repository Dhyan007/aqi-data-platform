CREATE TABLE IF NOT EXISTS bronze_ingestion_batches (
    batch_id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    record_count INTEGER NOT NULL,
    status TEXT NOT NULL,
    file_path TEXT,
    error_message TEXT
);