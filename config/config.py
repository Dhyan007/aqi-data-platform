import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

@dataclass(frozen=True)
class Settings:
    postgres_host: str
    postgres_port: int
    postgres_db: str
    postgres_user: str
    postgres_password: str

    openaq_api_key: str
    openaq_base_url: str = "https://api.openaq.org/v3"

    log_level: str = "INFO"

    @property
    def postgres_dsn(self) -> str:
        return (
            f"host={self.postgres_host} "
            f"port={self.postgres_port} "
            f"dbname={self.postgres_db} "
            f"user={self.postgres_user} "
            f"password={self.postgres_password}"
        )


def load_settings() -> Settings:
    required_vars = {
        "POSTGRES_HOST": "postgres_host",
        "POSTGRES_PORT": "postgres_port",
        "POSTGRES_DB": "postgres_db",
        "POSTGRES_USER": "postgres_user",
        "POSTGRES_PASSWORD": "postgres_password",
        "OPENAQ_API_KEY": "openaq_api_key",
    }

    missing_vars = [
        env_name
        for env_name in required_vars
        if not os.getenv(env_name)
    ]

    if missing_vars:
        raise ValueError(
            "Missing required environment variables: "
            + ", ".join(missing_vars)
        )

    try:
        postgres_port = int(os.getenv("POSTGRES_PORT"))
    except ValueError as exc:
        raise ValueError(
            "POSTGRES_PORT must be a valid integer."
        ) from exc

    return Settings(
        postgres_host=os.getenv("POSTGRES_HOST"),
        postgres_port=postgres_port,
        postgres_db=os.getenv("POSTGRES_DB"),
        postgres_user=os.getenv("POSTGRES_USER"),
        postgres_password=os.getenv("POSTGRES_PASSWORD"),
        openaq_api_key=os.getenv("OPENAQ_API_KEY"),
        openaq_base_url=os.getenv(
            "OPENAQ_BASE_URL",
            "https://api.openaq.org/v3",
        ),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
    )
