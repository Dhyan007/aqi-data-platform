import argparse
import logging
import subprocess
import sys
from pathlib import Path

from config.config import load_settings
from config.logging import setup_logging
from ingestion.incremental import run_incremental
from ml.monitoring.forecast_evaluation import main as run_evaluation
from ml.serving.batch_predict import main as run_batch_predict
from storage.bronze_writer import main as run_bronze
from storage.silver_processor import main as run_silver

logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run full AQI pipeline sync.")
    parser.add_argument(
        "--incremental-hours",
        type=int,
        default=0,
        help="Optional lookback hours for incremental API ingestion before warehouse sync.",
    )
    args = parser.parse_args()

    settings = load_settings()
    setup_logging(settings.log_level)

    if args.incremental_hours > 0:
        logger.info("=== Step 0: Incremental Ingestion (%dh) ===", args.incremental_hours)
        run_incremental(lookback_hours=args.incremental_hours)

    logger.info("=== Step 1/5: Bronze Writer ===")
    run_bronze()

    logger.info("=== Step 2/5: Silver Processor ===")
    run_silver()

    dbt_dir = Path(__file__).resolve().parent.parent / "dbt"
    dbt_bin = str(Path(sys.executable).parent / "dbt")

    logger.info("=== Step 3/5: dbt run & dbt test ===")
    subprocess.run([dbt_bin, "run", "--profiles-dir", "."], cwd=dbt_dir, check=True)
    subprocess.run([dbt_bin, "test", "--profiles-dir", "."], cwd=dbt_dir, check=True)

    logger.info("=== Step 4/5: Batch 24h Forecasting ===")
    run_batch_predict()

    logger.info("=== Step 5/5: Forecast Evaluation ===")
    run_evaluation()

    logger.info("=== Full pipeline sync completed successfully! ===")


if __name__ == "__main__":
    main()
