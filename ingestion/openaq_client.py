
import logging

import requests

from config.config import load_settings


logger = logging.getLogger(__name__)


def _get_headers():
    settings = load_settings()

    return {
        "X-API-Key": settings.openaq_api_key,
    }


def get_locations():
    settings = load_settings()

    url = f"{settings.openaq_base_url}/locations"

    params = {
        "iso": "IN",
        "limit": 100,
        "page": 1,
    }

    try:
        response = requests.get(
            url,
            headers=_get_headers(),
            params=params,
            timeout=30,
        )
        response.raise_for_status()

        data = response.json()

        logger.info(
            "Fetched %d locations from OpenAQ",
            len(data.get("results", [])),
        )

        return data

    except requests.RequestException:
        logger.exception("Failed to fetch OpenAQ locations")
        raise


def get_sensors(location_id):
    settings = load_settings()

    url = f"{settings.openaq_base_url}/locations/{location_id}/sensors"

    params = {
        "limit": 100,
        "page": 1,
    }

    try:
        response = requests.get(
            url,
            headers=_get_headers(),
            params=params,
            timeout=30,
        )
        response.raise_for_status()

        data = response.json()

        logger.info(
            "Fetched %d sensors for location %s",
            len(data.get("results", [])),
            location_id,
        )

        return data

    except requests.RequestException:
        logger.exception(
            "Failed to fetch sensors for location %s",
            location_id,
        )
        raise


def get_hourly_measurements(
    sensor_id,
    datetime_from,
    datetime_to,
):
    settings = load_settings()

    url = f"{settings.openaq_base_url}/sensors/{sensor_id}/hours"

    params = {
        "datetime_from": datetime_from,
        "datetime_to": datetime_to,
        "limit": 100,
        "page": 1,
    }

    try:
        response = requests.get(
            url,
            headers=_get_headers(),
            params=params,
            timeout=30,
        )
        response.raise_for_status()

        data = response.json()

        logger.info(
            "Fetched %d hourly measurements for sensor %s",
            len(data.get("results", [])),
            sensor_id,
        )

        return data

    except requests.RequestException:
        logger.exception(
            "Failed to fetch hourly measurements for sensor %s",
            sensor_id,
        )
        raise


if __name__ == "__main__":
    from config.logging import setup_logging

    settings = load_settings()
    setup_logging(settings.log_level)

    sensor_id = 30

    measurements = get_hourly_measurements(
        sensor_id=sensor_id,
        datetime_from="2026-10-01T00:00:00Z",
        datetime_to="2026-10-04T00:00:00Z",
    )

    logger.info(
        "Received %d measurements",
        len(measurements.get("results", [])),
    )
