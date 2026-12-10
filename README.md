# AQI Data Platform

An end-to-end data engineering and machine learning platform for **station-level, hourly PM2.5 forecasting (next 24 hours)** across India.

## Architecture Overview

```text
External APIs (OpenAQ v3, Open-Meteo)
        │
        ▼
Ingestion Layer (Python: discovery, backfill & incremental)
        │
        ▼
Bronze Layer (Partitioned Parquet + batch metadata in PostgreSQL)
        │
        ▼
Silver Layer (Cleaned, UTC-normalized, deduplicated, quality flags)
        │
        ▼
Gold Layer (dbt marts: hourly PM2.5, weather, environment, coverage + tests)
        │
        ├──► Orchestration (Apache Airflow DAG: aqi_data_pipeline)
        ├──► Analytics & Monitoring (Streamlit - upcoming)
        └──► ML Pipeline (Features ─► LightGBM/XGBoost ─► MLflow ─► FastAPI - upcoming)
```

## Tech Stack

- **Data Sources**: OpenAQ v3 (air quality), Open-Meteo (weather)
- **Ingestion & Storage**: Python (`requests`, `pandas`, `pyarrow`, `PyYAML`), Parquet, PostgreSQL (Docker)
- **Transformations & Data Quality**: dbt (`dbt-postgres`)
- **Orchestration**: Apache Airflow (Docker Compose)
- **ML & Serving (Upcoming)**: scikit-learn, LightGBM/XGBoost, MLflow, FastAPI, Streamlit, GitHub Actions

## Local Setup & Usage

1. **Clone the repository and create a virtual environment**
   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure environment variables**
   ```bash
   cp .env.example .env
   ```
   Update `.env` with your `OPENAQ_API_KEY` and PostgreSQL settings.

3. **Start PostgreSQL and Airflow with Docker**
   ```bash
   docker compose up -d
   ```
   - Airflow UI: `http://localhost:8080` (DAG: `aqi_data_pipeline`, runs every 6 hours)

4. **Manual Pipeline Execution (Optional)**
   ```bash
   python -m ingestion.database
   python -m ingestion.load_locations
   python -m ingestion.station_discovery
   python -m ingestion.backfill --start-date 2026-10-01 --end-date 2026-11-30
   python -m ingestion.incremental --lookback-hours 48
   python -m storage.bronze_writer
   python -m storage.silver_processor
   cd dbt && dbt run && dbt test
   ```

## Roadmap

- [x] **Phase 0**: Project foundation, Dockerized PostgreSQL, centralized config & logging
- [x] **Phase 1**: Station/sensor discovery, Open-Meteo client, historical backfill & incremental ingestion
- [x] **Phase 2**: Bronze layer (partitioned Parquet + batch metadata)
- [x] **Phase 3**: Silver layer (cleaning, UTC normalization, deduplication, quality flags)
- [x] **Phase 4–5**: Gold marts & dbt data quality tests
- [x] **Phase 6**: Airflow orchestration (`aqi_data_pipeline`)
- [ ] **Phase 7**: ML forecasting (feature engineering, baseline, LightGBM/XGBoost, MLflow)
- [ ] **Phase 8**: FastAPI serving & batch forecasting
- [ ] **Phase 9–10**: Monitoring, Streamlit dashboard, CI/CD & deployment