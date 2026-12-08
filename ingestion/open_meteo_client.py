
import logging
from datetime import datetime, timedelta, timezone

import requests

logger = logging.getLogger(__name__)

HISTORICAL_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

HOURLY_VARIABLES = [
    "temperature_2m",
    "relative_humidity_2m",
    "wind_speed_10m",
    "wind_direction_10m",
    "precipitation",
    "surface_pressure",
]

REQUEST_TIMEOUT = 30


def get_historical_weather(
    latitude,
    longitude,
    start_date,
    end_date,
):
    """
    Fetch historical hourly weather data from Open-Meteo.

    Args:
        latitude: Station latitude.
        longitude: Station longitude.
        start_date: Start date (YYYY-MM-DD).
        end_date: End date (YYYY-MM-DD).

    Returns:
        Dictionary containing hourly weather data.
    """

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": start_date,
        "end_date": end_date,
        "hourly": ",".join(HOURLY_VARIABLES),
        "timezone": "UTC",
    }

    try:
        logger.info(
            "Fetching historical weather for coordinates (%s, %s)",
            latitude,
            longitude,
        )

        response = requests.get(
            HISTORICAL_URL,
            params=params,
            timeout=REQUEST_TIMEOUT,
        )

        response.raise_for_status()

        data = response.json()

        record_count = len(data.get("hourly", {}).get("time", []))

        logger.info(
            "Retrieved %s historical hourly weather records",
            record_count,
        )

        return data

    except requests.RequestException:
        logger.exception("Failed to fetch historical weather")
        raise


def get_recent_weather(
    latitude,
    longitude,
    past_days=2,
    forecast_days=1,
):
    """
    Fetch recent and forecast hourly weather data.

    Args:
        latitude: Station latitude.
        longitude: Station longitude.
        past_days: Number of previous days to retrieve.
        forecast_days: Number of forecast days to retrieve.

    Returns:
        Dictionary containing hourly weather data.
    """

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "hourly": ",".join(HOURLY_VARIABLES),
        "past_days": past_days,
        "forecast_days": forecast_days,
        "timezone": "UTC",
    }

    try:
        logger.info(
            "Fetching recent weather for coordinates (%s, %s)",
            latitude,
            longitude,
        )

        response = requests.get(
            FORECAST_URL,
            params=params,
            timeout=REQUEST_TIMEOUT,
        )

        response.raise_for_status()

        data = response.json()

        record_count = len(data.get("hourly", {}).get("time", []))

        logger.info(
            "Retrieved %s recent/forecast hourly weather records",
            record_count,
        )

        return data

    except requests.RequestException:
        logger.exception("Failed to fetch recent weather")
        raise


if __name__ == "__main__":
    from config.logging import setup_logging

    setup_logging()

    # Velachery Res. Area, Chennai
    latitude = 13.0052189
    longitude = 80.2398125

    # Use dates sufficiently in the past for archive availability.
    end_date = datetime.now(timezone.utc).date() - timedelta(days=8)
    start_date = end_date - timedelta(days=2)

    logger.info("Running Open-Meteo historical weather smoke test")

    weather = get_historical_weather(
        latitude=latitude,
        longitude=longitude,
        start_date=start_date.isoformat(),
        end_date=end_date.isoformat(),
    )

    hourly_records = weather.get("hourly", {}).get("time", [])

    logger.info(
        "Smoke test completed: %s hourly records across 3 days",
        len(hourly_records),
    )
