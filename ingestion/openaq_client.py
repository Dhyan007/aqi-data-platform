
import logging
import time

import requests

from config.config import load_settings


logger = logging.getLogger(__name__)

PAGE_SIZE = 100
REQUEST_TIMEOUT = 30
PAGE_DELAY = 0.2


def _get_headers():
    settings = load_settings()

    return {
        "X-API-Key": settings.openaq_api_key,
    }


def _get_all_pages(endpoint, params=None):
    """
    Fetch all pages from an OpenAQ v3 endpoint.

    Stops when:
    - The API returns no results.
    - The API returns fewer results than the requested page size.
    """

    settings = load_settings()

    url = f"{settings.openaq_base_url.rstrip('/')}/{endpoint.lstrip('/')}"

    request_params = dict(params or {})
    request_params["limit"] = PAGE_SIZE

    all_results = []
    page = 1

    while True:
        request_params["page"] = page

        try:
            response = requests.get(
                url,
                headers=_get_headers(),
                params=request_params,
                timeout=REQUEST_TIMEOUT,
            )

            response.raise_for_status()
            data = response.json()

        except requests.RequestException:
            logger.exception(
                "OpenAQ request failed: endpoint=%s page=%d",
                endpoint,
                page,
            )
            raise

        except ValueError:
            logger.exception(
                "Invalid JSON response from OpenAQ: endpoint=%s page=%d",
                endpoint,
                page,
            )
            raise

        results = data.get("results", [])

        if not results:
            break

        all_results.extend(results)

        logger.info(
            "Fetched page %d from %s: %d records",
            page,
            endpoint,
            len(results),
        )

        if len(results) < PAGE_SIZE:
            break

        page += 1
        time.sleep(PAGE_DELAY)

    logger.info(
        "Completed pagination for %s: %d total records",
        endpoint,
        len(all_results),
    )

    return {
        "results": all_results
    }


def get_locations():
    return _get_all_pages(
        endpoint="locations",
        params={
            "iso": "IN",
        },
    )


def get_sensors(location_id):
    return _get_all_pages(
        endpoint=f"locations/{location_id}/sensors",
    )


def get_hourly_measurements(
    sensor_id,
    datetime_from,
    datetime_to,
):
    return _get_all_pages(
        endpoint=f"sensors/{sensor_id}/hours",
        params={
            "datetime_from": datetime_from,
            "datetime_to": datetime_to,
        },
    )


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
        len(measurements["results"]),
    )
