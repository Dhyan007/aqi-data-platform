
import logging

from config.config import load_settings
from config.logging import setup_logging
from ingestion.openaq_client import get_locations
from ingestion.database import get_connection


logger = logging.getLogger(__name__)
from datetime import datetime

def parse_datetime(value):
    if value is None:
        return None

    if isinstance(value, dict):
        value = value.get("utc")

    if value is None:
        return None

    return datetime.fromisoformat(value.replace("Z", "+00:00"))
def load_locations():
    response = get_locations()
    locations = response.get("results", [])

    if not locations:
        logger.warning("No locations received from OpenAQ")
        return

    insert_query = """
        INSERT INTO locations (
            id,
            name,
            locality,
            timezone,
            country_code,
            country_name,
            provider_name,
            owner_name,
            is_mobile,
            is_monitor,
            latitude,
            longitude,
            bounds,
            datetime_first,
            datetime_last
        )
        VALUES (
            %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s
        )
        ON CONFLICT (id)
        DO UPDATE SET
            name = EXCLUDED.name,
            locality = EXCLUDED.locality,
            timezone = EXCLUDED.timezone,
            country_code = EXCLUDED.country_code,
            country_name = EXCLUDED.country_name,
            provider_name = EXCLUDED.provider_name,
            owner_name = EXCLUDED.owner_name,
            is_mobile = EXCLUDED.is_mobile,
            is_monitor = EXCLUDED.is_monitor,
            latitude = EXCLUDED.latitude,
            longitude = EXCLUDED.longitude,
            bounds = EXCLUDED.bounds,
            datetime_first = EXCLUDED.datetime_first,
            datetime_last = EXCLUDED.datetime_last,
            updated_at = CURRENT_TIMESTAMP;
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            for location in locations:
                country = location.get("country") or {}
                provider = location.get("provider") or {}
                owner = location.get("owner") or {}
                coordinates = location.get("coordinates") or {}

                cur.execute(
                    insert_query,
                    (
                        location["id"],
                        location.get("name"),
                        location.get("locality"),
                        location.get("timezone"),
                        country.get("code"),
                        country.get("name"),
                        provider.get("name"),
                        owner.get("name"),
                        location.get("isMobile"),
                        location.get("isMonitor"),
                        coordinates.get("latitude"),
                        coordinates.get("longitude"),
                        location.get("bounds"),
                        parse_datetime(location.get("datetimeFirst")),
                        parse_datetime(location.get("datetimeLast")),
                    ),
                )

        conn.commit()

    logger.info("Loaded %d locations", len(locations))


if __name__ == "__main__":
    settings = load_settings()
    setup_logging(settings.log_level)

    logger.info("Starting OpenAQ location ingestion")

    try:
        load_locations()
        logger.info("Location ingestion completed successfully")

    except Exception:
        logger.exception("Location ingestion failed")
        raise
