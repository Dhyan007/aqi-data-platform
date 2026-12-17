from datetime import datetime

from pydantic import BaseModel, Field


class PredictRequest(BaseModel):
    station_id: int
    forecast_horizon: int = Field(default=24, ge=1, le=24)


class ForecastPoint(BaseModel):
    timestamp: datetime
    horizon: int
    predicted_pm25: float


class PredictResponse(BaseModel):
    station_id: int
    model_version: str
    forecast: list[ForecastPoint]