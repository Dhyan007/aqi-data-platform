
import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st
import yaml

# Bridge Streamlit Cloud Secrets into environment variables before importing DB config
try:
    for _key in (
        "DATABASE_URL",
        "POSTGRES_HOST",
        "POSTGRES_PORT",
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "POSTGRES_SSLMODE",
    ):
        if _key in st.secrets and _key not in os.environ:
            os.environ[_key] = str(st.secrets[_key])
except Exception:  # noqa: BLE001, S110
    pass

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
from ingestion.database import get_connection

st.set_page_config(
    page_title="AQI Data Platform",
    page_icon="🌍",
    layout="wide",
)

st.title("🌍 AQI Data Platform")
st.caption("Air quality analytics, PM2.5 forecasting and pipeline monitoring")


def query_df(query, params=None):
    """Execute a PostgreSQL query and return a DataFrame."""
    with get_connection() as conn:
        cursor = conn.execute(query, params or ())
        rows = cursor.fetchall()
        columns = [column.name for column in cursor.description]
    return pd.DataFrame(rows, columns=columns)




@st.cache_data(ttl=60)
def get_stations():
    config_path = PROJECT_ROOT / "config" / "stations.yaml"

    with open(config_path, "r") as file:
        config = yaml.safe_load(file)

    configured_stations = config["stations"]

    return pd.DataFrame([
        {
            "station_id": int(station["station_id"]),
            "station_name": station["name"],
            "locality": station["city"],
        }
        for station in configured_stations
    ])


@st.cache_data(ttl=60)
def get_environment(station_id):
    return query_df("""
        SELECT
            hour,
            pm25_mean,
            temperature,
            relative_humidity,
            wind_speed,
            precipitation
        FROM gold_station_hourly_environment
        WHERE station_id = %s
        ORDER BY hour;
    """, (station_id,))


@st.cache_data(ttl=60)
def get_coverage(station_id):
    return query_df("""
        SELECT date, expected_hours, observed_hours, coverage_percentage
        FROM gold_station_coverage
        WHERE station_id = %s
        ORDER BY date;
    """, (station_id,))


@st.cache_data(ttl=60)
def get_latest_forecasts(station_id):
    return query_df("""
        WITH latest AS (
            SELECT MAX(forecast_origin) AS forecast_origin
            FROM gold_pm25_forecasts
            WHERE station_id = %s
        )
        SELECT
            f.target_timestamp,
            f.predicted_pm25,
            f.forecast_origin,
            f.model_version
        FROM gold_pm25_forecasts AS f
        INNER JOIN latest AS l
            ON f.forecast_origin = l.forecast_origin
        WHERE f.station_id = %s
        ORDER BY f.target_timestamp;
    """, (station_id, station_id))


@st.cache_data(ttl=60)
def get_performance():
    return query_df("""
        SELECT
            horizon,
            COUNT(*) AS sample_count,
            AVG(absolute_error) AS mae,
            SQRT(AVG(POWER(predicted_pm25 - actual_pm25, 2))) AS rmse,
            AVG(bias) AS mean_bias
        FROM gold_forecast_performance
        GROUP BY horizon
        ORDER BY horizon;
    """)


@st.cache_data(ttl=60)
def get_pipeline_batches():
    # Inspect the table so the dashboard does not assume a particular
    # batch timestamp column name.
    columns = query_df("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'bronze_ingestion_batches'
        ORDER BY ordinal_position;
    """)

    if columns.empty:
        return pd.DataFrame()

    available = columns["column_name"].tolist()
    timestamp_candidates = [
        "created_at",
        "started_at",
        "completed_at",
        "ingested_at",
        "batch_started_at",
    ]

    order_column = next(
        (name for name in timestamp_candidates if name in available),
        None,
    )

    if order_column:
        query = f"""
            SELECT *
            FROM bronze_ingestion_batches
            ORDER BY "{order_column}" DESC
            LIMIT 30;
        """
    else:
        query = """
            SELECT *
            FROM bronze_ingestion_batches
            LIMIT 30;
        """

    return query_df(query)


# Load station choices
try:
    stations = get_stations()
except Exception as exc:# noqa: BLE001 
    st.error(f"Could not load stations: {exc}")
    st.stop()

if stations.empty:
    st.warning("No monitoring stations found in gold_station_metadata.")
    st.stop()

station_labels = {
    int(row.station_id): (
        f"{row.station_name} — "
        f"{row.locality if pd.notna(row.locality) else 'Unknown locality'} "
        f"(ID: {row.station_id})"
    )
    for row in stations.itertuples()
}

station_id = st.sidebar.selectbox(
    "Select monitoring station",
    options=list(station_labels.keys()),
    format_func=lambda value: station_labels[value],
)

tab1, tab2, tab3, tab4 = st.tabs([
    "AQI Analytics",
    "24h Forecast",
    "Model Performance",
    "Pipeline Health",
])


# ---------------------------------------------------------
# TAB 1 — AQI ANALYTICS
# ---------------------------------------------------------
with tab1:
    st.header("Historical air quality and weather")

    try:
        environment = get_environment(station_id)
        coverage = get_coverage(station_id)

        if environment.empty:
            st.info("No environmental observations for this station.")
        else:
            environment["hour"] = pd.to_datetime(environment["hour"])
            environment = environment.set_index("hour")

            st.subheader("PM2.5 history")
            st.line_chart(environment[["pm25_mean"]])

            st.subheader("Weather observations")
            weather_columns = [
                "temperature",
                "relative_humidity",
                "wind_speed",
                "precipitation",
            ]
            available_weather = [
                column for column in weather_columns
                if column in environment.columns
                and environment[column].notna().any()
            ]

            if available_weather:
                st.line_chart(environment[available_weather])
            else:
                st.info("No weather observations available.")

        st.subheader("Station data coverage")

        if coverage.empty:
            st.info("No coverage records available.")
        else:
            coverage["date"] = pd.to_datetime(coverage["date"])
            st.line_chart(
                coverage.set_index("date")[["coverage_percentage"]]
            )
            st.dataframe(coverage, use_container_width=True)

    except Exception as exc:# noqa: BLE001 
        st.error(f"AQI Analytics error: {exc}")


# ---------------------------------------------------------
# TAB 2 — 24-HOUR FORECAST
# ---------------------------------------------------------
with tab2:
    st.header("Latest PM2.5 forecast")

    try:
        forecasts = get_latest_forecasts(station_id)

        actuals = query_df("""
            SELECT hour, pm25_mean
            FROM gold_station_hourly_pm25
            WHERE station_id = %s
            ORDER BY hour DESC
            LIMIT 48;
        """, (station_id,))

        if forecasts.empty:
            st.info("No forecasts found. Run the batch forecasting job first.")
        else:
            forecasts["target_timestamp"] = pd.to_datetime(
                forecasts["target_timestamp"]
            )

            st.write(
                f"Forecast origin: {forecasts['forecast_origin'].iloc[0]}"
            )
            st.write(
                f"Model version: {forecasts['model_version'].iloc[0]}"
            )

            chart = forecasts.set_index("target_timestamp")[
                ["predicted_pm25"]
            ]

            if not actuals.empty:
                actuals["hour"] = pd.to_datetime(actuals["hour"])
                actuals = (
                    actuals.sort_values("hour")
                    .set_index("hour")[["pm25_mean"]]
                    .rename(columns={"pm25_mean": "actual_pm25"})
                )
                chart = chart.join(actuals, how="outer")

            st.line_chart(chart)
            st.dataframe(forecasts, use_container_width=True)

    except Exception as exc:# noqa: BLE001 
        st.error(f"Forecast tab error: {exc}")


# ---------------------------------------------------------
# TAB 3 — MODEL PERFORMANCE
# ---------------------------------------------------------
with tab3:
    st.header("Forecast model evaluation")

    try:
        performance = get_performance()

        if performance.empty:
            st.info(
                "No evaluated forecasts yet. Run "
                "`python -m ml.monitoring.forecast_evaluation` "
                "after actual observations become available."
            )
        else:
            total_samples = int(performance["sample_count"].sum())

            # Overall metrics weighted across all evaluated forecast rows.
            overall = query_df("""
                SELECT
                    COUNT(*) AS sample_count,
                    AVG(absolute_error) AS mae,
                    SQRT(AVG(POWER(predicted_pm25 - actual_pm25, 2))) AS rmse,
                    AVG(bias) AS mean_bias
                FROM gold_forecast_performance;
            """).iloc[0]

            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Evaluated forecasts", f"{total_samples:,}")
            col2.metric("Overall MAE", f"{overall['mae']:.2f}")
            col3.metric("Overall RMSE", f"{overall['rmse']:.2f}")
            col4.metric("Mean bias", f"{overall['mean_bias']:.2f}")

            st.subheader("Error by forecast horizon")
            st.line_chart(
                performance.set_index("horizon")[["mae", "rmse"]]
            )
            st.dataframe(performance, use_container_width=True)

    except Exception as exc:# noqa: BLE001 
        st.error(f"Performance tab error: {exc}")


# ---------------------------------------------------------
# TAB 4 — PIPELINE HEALTH
# ---------------------------------------------------------
with tab4:
    st.header("Bronze ingestion pipeline")

    try:
        batches = get_pipeline_batches()

        if batches.empty:
            st.info("No ingestion batch records found.")
        else:
            st.subheader("Latest ingestion batches")
            st.dataframe(batches, use_container_width=True)

            # Show useful summary metrics when the relevant fields exist.
            columns = batches.columns.tolist()

            status_column = next(
                (name for name in ["status", "batch_status"] if name in columns),
                None,
            )
            count_column = next(
                (
                    name for name in [
                        "record_count",
                        "records_processed",
                        "row_count",
                        "records_loaded",
                    ]
                    if name in columns
                ),
                None,
            )

            col1, col2 = st.columns(2)

            if status_column:
                col1.metric(
                    "Latest batch status",
                    str(batches.iloc[0][status_column]),
                )

            if count_column:
                col2.metric(
                    "Latest batch record count",
                    str(batches.iloc[0][count_column]),
                )

            if not status_column:
                st.caption(
                    "No recognized status column found; inspect the batch "
                    "table above for its available fields."
                )

    except Exception as exc:# noqa: BLE001 
        st.error(f"Pipeline Health error: {exc}")


st.sidebar.divider()
st.sidebar.caption("Data refresh interval: 60 seconds")
st.sidebar.button(
    "Refresh dashboard",
    on_click=st.cache_data.clear,
)
