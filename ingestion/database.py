
import os
import psycopg
from dotenv import load_dotenv
from config.config import load_settings

settings = load_settings()

load_dotenv()

def get_connection():
    return psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        dbname=settings.postgres_db,
        user=settings.postgres_user,
        password=settings.postgres_password,
    )


if __name__ == "__main__":

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute(
                "SELECT current_database(), current_user;"
            )

            result = cur.fetchone()

            print("Database:", result[0])
            print("User:", result[1])
