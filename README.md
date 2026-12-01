# AQI Data Platform

An end-to-end data engineering and machine learning platform for **station-level, hourly PM2.5 forecasting (next 24 hours)** across India.

## Architecture Overview

```text
External APIs (OpenAQ v3, Open-Meteo)
        │
        ▼
Ingestion Layer (Python: backfill & incremental)
        │
        ▼
Bronze Layer (Raw JSON / Parquet + ingestion metadata)
        │
        ▼
Silver Layer (Cleaned, UTC-normalized, deduplicated, quality flags)
        │
        ▼
Gold Layer (dbt marts: hourly PM2.5, weather, environment, coverage)
        │
        ├──► Analytics & Monitoring (Streamlit)
        └──► ML Pipeline (Features ─► LightGBM/XGBoost ─► MLflow ─► FastAPI + Batch Scoring)
```

## Tech Stack (Planned & In Progress)

- **Data Sources**: OpenAQ v3 (air quality), Open-Meteo (weather)
- **Ingestion & Processing**: Python (`requests`, `pandas`, `pyarrow`)
- **Storage & Warehouse**: PostgreSQL (Docker), Parquet
- **Transformations & Data Quality**: dbt
- **Orchestration**: Apache Airflow
- **ML & MLOps**: scikit-learn, LightGBM/XGBoost, MLflow, FastAPI
- **Dashboard & CI/CD**: Streamlit, GitHub Actions

## Local Setup (Current)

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

3. **Start PostgreSQL with Docker**
   ```bash
   docker compose up -d
   ```

4. **Verify database connection & load initial station metadata**
   ```bash
   python -m ingestion.database
   python -m ingestion.load_locations
   ```

## Roadmap

- [x] **Phase 0**: Project foundation, Dockerized PostgreSQL, centralized config & logging
- [ ] **Phase 1**: Station/sensor discovery, Open-Meteo client, historical backfill & incremental ingestion
- [ ] **Phase 2**: Bronze layer (raw Parquet + batch metadata)
- [ ] **Phase 3**: Silver layer (cleaning, UTC normalization, deduplication, quality flags)
- [ ] **Phase 4–5**: Gold marts & dbt data quality tests
- [ ] **Phase 6**: Airflow orchestration
- [ ] **Phase 7–9**: ML forecasting, MLflow, FastAPI serving, batch scoring & monitoring
- [ ] **Phase 10**: CI/CD & deployment