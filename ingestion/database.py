import logging

import psycopg

from config.config import load_settings
from config.logging import setup_logging

logger = logging.getLogger(__name__)


def get_connection():
    settings = load_settings()
    return psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        dbname=settings.postgres_db,
        user=settings.postgres_user,
        password=settings.postgres_password,
        sslmode=settings.postgres_sslmode,
        prepare_threshold=None,
    )


if __name__ == "__main__":
    settings = load_settings()
    setup_logging(settings.log_level)

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT current_database(), current_user;")
        result = cur.fetchone()
        logger.info("Connected! Database=%s | User=%s", result[0], result[1])
