import pytest
from pydantic import ValidationError

from ml.serving.schemas import PredictRequest


def test_predict_request_valid():
    request = PredictRequest(
        station_id=50,
        forecast_horizon=24,
    )

    assert request.station_id == 50
    assert request.forecast_horizon == 24


def test_predict_request_rejects_horizon_above_24():
    with pytest.raises(ValidationError):
        PredictRequest(
            station_id=50,
            forecast_horizon=48,
        )