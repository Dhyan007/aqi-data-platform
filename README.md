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
        ├──► ML Pipeline (Features ─► Baseline / Ridge / LightGBM ─► MLflow ─► Promotion Gate)
        ├──► Serving (FastAPI real-time API + Batch Forecasting ─► gold_pm25_forecasts)
        └──► Monitoring & UI (Forecast Evaluation + 4-tab Streamlit Dashboard)
```

## Tech Stack

- **Data Sources**: OpenAQ v3 (PM2.5), Open-Meteo (hourly weather)
- **Ingestion & Processing**: Python (`requests`, `pandas`, `pyarrow`, `PyYAML`)
- **Storage & Warehouse**: PostgreSQL (Docker), Parquet
- **Transformations & Data Quality**: dbt (`dbt-postgres`)
- **Orchestration**: Apache Airflow (Docker Compose)
- **ML & MLOps**: scikit-learn, LightGBM, MLflow
- **Serving & UI**: FastAPI, Pydantic, Uvicorn, Streamlit
- **CI/CD & Quality**: `pytest`, `ruff`, GitHub Actions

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
   - Airflow UI: `http://localhost:8080` (DAG: `aqi_data_pipeline`)

4. **Run the Data Engineering Pipeline (Manual)**
   ```bash
   python -m ingestion.database
   python -m ingestion.load_locations
   python -m ingestion.station_discovery
   python -m ingestion.backfill --start-date 2026-10-01 --end-date 2026-11-30
   python -m ingestion.incremental --lookback-hours 48
   python -m storage.bronze_writer
   python -m storage.silver_processor
   cd dbt && dbt run && dbt test && cd ..
   ```

5. **Run the ML Pipeline**
   ```bash
   python -m ml.features.build_features
   python -m ml.training.baseline
   python -m ml.training.train
   python -m ml.registry.promote
   ```

6. **Serve Predictions & Launch Dashboard**
   ```bash
   # Real-time FastAPI service (Swagger docs at http://localhost:8000/docs)
   uvicorn ml.serving.app:app --reload

   # Batch 24h forecasts
   python -m ml.serving.batch_predict

   # Forecast evaluation
   python -m ml.monitoring.forecast_evaluation

   # Streamlit dashboard (http://localhost:8501)
   streamlit run dashboard/app.py
   ```

7. **Run Tests & Linter**
   ```bash
   ruff check .
   pytest
   ```

## Roadmap

- [x] **Phase 0**: Project foundation, Dockerized PostgreSQL, centralized config & logging
- [x] **Phase 1**: Station/sensor discovery, Open-Meteo client, historical backfill & incremental ingestion
- [x] **Phase 2**: Bronze layer (partitioned Parquet + batch metadata)
- [x] **Phase 3**: Silver layer (cleaning, UTC normalization, deduplication, quality flags)
- [x] **Phase 4–5**: Gold marts & dbt data quality tests
- [x] **Phase 6**: Airflow orchestration (`aqi_data_pipeline`)
- [x] **Phase 7**: ML forecasting (feature engineering, baseline, Ridge, LightGBM, MLflow & promotion gate)
- [x] **Phase 8**: FastAPI serving & batch forecasting (`gold_pm25_forecasts`)
- [x] **Phase 9**: Forecast evaluation & 4-tab Streamlit dashboard
- [x] **Phase 10**: Unit tests (`pytest`), linting (`ruff`), and GitHub Actions CI