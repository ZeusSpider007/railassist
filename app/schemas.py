from datetime import date, datetime, time
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models import JourneyState


class PNRDetails(BaseModel):
    pnr: str = Field(min_length=10, max_length=10)
    train_number: str
    train_name: str
    journey_date: date
    boarding_station: str
    destination_station: str
    departure_time: time
    arrival_time: time
    coach_number: str | None = None
    seat_number: str | None = None
    travel_class: str | None = None
    passenger_status: str | None = None
    booking_status: str | None = None
    platform_number: str | None = None
    delay_minutes: int | None = None
    is_cancelled: bool = False
    raw_payload: dict[str, Any] | None = None


class JourneyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    pnr: str
    train_number: str
    train_name: str
    journey_date: date
    boarding_station: str
    destination_station: str
    departure_time: time
    arrival_time: time
    coach_number: str | None
    seat_number: str | None
    travel_class: str | None
    passenger_status: str | None
    booking_status: str | None
    platform_number: str | None
    delay_minutes: int | None
    is_cancelled: bool
    state: JourneyState
    last_fetched_at: datetime | None
    created_at: datetime
    updated_at: datetime


class JourneyChange(BaseModel):
    field_name: str
    old_value: str | None
    new_value: str | None


class AddJourneyResult(BaseModel):
    created: bool
    journey: JourneyRead


class RefreshJourneyResult(BaseModel):
    pnr: str
    journey: JourneyRead | None = None
    changes: list[JourneyChange] = Field(default_factory=list)
    error: str | None = None
