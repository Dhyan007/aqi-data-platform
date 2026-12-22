import os
from dataclasses import dataclass
from urllib.parse import parse_qs, unquote, urlparse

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
    postgres_sslmode: str = "prefer"
    openaq_base_url: str = "https://api.openaq.org/v3"
    log_level: str = "INFO"

    @property
    def postgres_dsn(self) -> str:
        return (
            f"host={self.postgres_host} "
            f"port={self.postgres_port} "
            f"dbname={self.postgres_db} "
            f"user={self.postgres_user} "
            f"password={self.postgres_password} "
            f"sslmode={self.postgres_sslmode}"
        )


def load_settings() -> Settings:
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        parsed = urlparse(database_url)
        qs = parse_qs(parsed.query)
        sslmode = qs.get("sslmode", ["require"])[0]
        host = parsed.hostname or ""
        port = parsed.port or 5432
        db = (parsed.path or "").lstrip("/")
        user = unquote(parsed.username or "")
        password = unquote(parsed.password or "")

        # Export individual vars so dbt profiles.yml works seamlessly too
        os.environ["POSTGRES_HOST"] = host
        os.environ["POSTGRES_PORT"] = str(port)
        os.environ["POSTGRES_DB"] = db
        os.environ["POSTGRES_USER"] = user
        os.environ["POSTGRES_PASSWORD"] = password
        os.environ["POSTGRES_SSLMODE"] = sslmode
    else:
        required = [
            "POSTGRES_HOST",
            "POSTGRES_PORT",
            "POSTGRES_DB",
            "POSTGRES_USER",
            "POSTGRES_PASSWORD",
        ]
        missing = [v for v in required if not os.getenv(v)]
        if missing:
            raise ValueError(
                "Missing required environment variables: " + ", ".join(missing)
            )
        try:
            port = int(os.environ["POSTGRES_PORT"])
        except ValueError as exc:
            raise ValueError("POSTGRES_PORT must be a valid integer.") from exc

        host = os.environ["POSTGRES_HOST"]
        db = os.environ["POSTGRES_DB"]
        user = os.environ["POSTGRES_USER"]
        password = os.environ["POSTGRES_PASSWORD"]
        sslmode = os.getenv("POSTGRES_SSLMODE", "prefer")

    openaq_api_key = os.getenv("OPENAQ_API_KEY", "not_set")

    return Settings(
        postgres_host=host,
        postgres_port=port,
        postgres_db=db,
        postgres_user=user,
        postgres_password=password,
        postgres_sslmode=sslmode,
        openaq_api_key=openaq_api_key,
        openaq_base_url=os.getenv("OPENAQ_BASE_URL", "https://api.openaq.org/v3"),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
    )
