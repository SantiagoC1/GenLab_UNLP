from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class RouteSampleResponse(BaseModel):
    sample_id: int
    study_id: int
    volume_ml: float
    taken_at: datetime


class RouteStopResponse(BaseModel):
    laboratory_id: int
    laboratory: str
    address: str
    province: str
    position: int
    latitude: float | None = None
    longitude: float | None = None
    picked_up_at: datetime | None = None
    samples: list[RouteSampleResponse] = Field(
        default_factory=list
    )


class DailyRouteResponse(BaseModel):
    id: int | None = None
    date: date
    province: str | None = None
    arrived_at: datetime | None = None
    stops: list[RouteStopResponse]


class PickupResponse(BaseModel):
    laboratory_id: int = Field(gt=0)
    picked_up_at: datetime
    status: Literal["Completed"]