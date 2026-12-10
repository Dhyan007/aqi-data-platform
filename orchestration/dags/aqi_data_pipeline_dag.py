
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator


default_args = {
    "owner": "dhyan",
    "depends_on_past": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
}


with DAG(
    dag_id="aqi_data_pipeline",
    default_args=default_args,
    description="AQI ingestion, storage and dbt transformation pipeline",
    start_date=datetime(2026, 1, 1),
    schedule="0 */6 * * *",
    catchup=False,
    max_active_runs=1,
    tags=["aqi", "data-engineering"],
) as dag:

    incremental_ingestion = BashOperator(
        task_id="incremental_ingestion",
        bash_command=(
            "cd /opt/airflow/project && "
            "python -m ingestion.incremental --lookback-hours 48"
        ),
    )

    build_bronze = BashOperator(
        task_id="build_bronze",
        bash_command=(
            "cd /opt/airflow/project && "
            "python -m storage.bronze_writer"
        ),
    )

    build_silver = BashOperator(
        task_id="build_silver",
        bash_command=(
            "cd /opt/airflow/project && "
            "python -m storage.silver_processor"
        ),
    )

    dbt_run = BashOperator(
        task_id="dbt_run",
        bash_command=(
            "cd /opt/airflow/project/dbt && dbt run"
        ),
    )

    dbt_test = BashOperator(
        task_id="dbt_test",
        bash_command=(
            "cd /opt/airflow/project/dbt && dbt test"
        ),
    )

    (
        incremental_ingestion
        >> build_bronze
        >> build_silver
        >> dbt_run
        >> dbt_test
    )
