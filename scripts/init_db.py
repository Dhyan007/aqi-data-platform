import logging
from pathlib import Path

from config.logging import setup_logging
from ingestion.database import get_connection

logger = logging.getLogger(__name__)


def init_db() -> None:
    setup_logging()
    sql_dir = Path(__file__).resolve().parent.parent / "sql"
    with get_connection() as conn, conn.cursor() as cur:
        for sql_file in sorted(sql_dir.glob("*.sql")):
            logger.info("Applying %s...", sql_file.name)
            cur.execute(sql_file.read_text(encoding="utf-8"))
        conn.commit()
    logger.info("All database tables initialized successfully.")


if __name__ == "__main__":
    init_db()
