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
    samples: list[RouteSampleResponse] = Field(default_factory=list)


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


class DeliveryStatusResponse(BaseModel):
    route_id: int | None
    date: date
    total_stops: int = Field(ge=0)
    completed_stops: int = Field(ge=0)
    can_deliver: bool
    delivered_at: datetime | None = None
    study_count: int | None = Field(default=None, ge=0)


class DeliveryResponse(BaseModel):
    route_id: int
    date: date
    delivered_at: datetime
    study_count: int = Field(gt=0)
    batch_ids: list[int]


class BatchResponse(BaseModel):
    id: int
    state: Literal[
        "Abierto",
        "Cerrado",
        "Autorizado",
        "RetiroProgramado",
        "EnViajeACorea",
    ]
    study_count: int = Field(ge=0)
    is_urgent: bool
    closure_reason: (
        Literal[
            "capacity",
            "pompe_urgent",
        ]
        | None
    ) = None
    created_at: datetime
    closed_at: datetime | None = None
    authorized_at: datetime | None = None
    authorization_started_at: datetime | None = None
    has_csv: bool = False
    has_permit: bool = False
    authorization_error: str | None = None
    can_authorize: bool = False
    can_schedule_pickup: bool = False
    scheduled_pickup_at: datetime | None = None
    collected_at: datetime | None = None
    fedex_url: str | None = None
    fedex_request_status: (
        Literal[
            "requesting",
            "confirmed",
            "rejected",
            "uncertain",
        ]
        | None
    ) = None
    fedex_request_error: str | None = None


class BatchStudyResponse(BaseModel):
    id: int
    batch_id: int
    state: str
    pompe_urgent: bool


class FedexScheduleRequest(BaseModel):
    scheduled_at: datetime


class FedexShipmentResponse(BaseModel):
    batch_id: int = Field(gt=0)
    scheduled_pickup_at: datetime
    collected_at: datetime | None = None
    status: Literal[
        "Programado",
        "Retirado",
    ]
    tracking_url: str


class BatchAuthorizationResponse(BaseModel):
    batch_id: int

    state: Literal[
        "Autorizado",
        "RetiroProgramado",
        "EnViajeACorea",
    ]

    authorized_at: datetime
    has_csv: bool
    has_permit: bool
