from datetime import date
from typing import Any

from sqlalchemy import asc, select
from sqlalchemy.orm import Session

from app.models import Journey, JourneyState, JourneyUpdate, NotificationLog, NotificationType
from app.schemas import JourneyChange, PNRDetails
from app.time_utils import utcnow

TRACKED_FIELDS: tuple[tuple[str, str], ...] = (
    ("train_number", "train_number"),
    ("train_name", "train_name"),
    ("journey_date", "journey_date"),
    ("boarding_station", "boarding_station"),
    ("destination_station", "destination_station"),
    ("departure_time", "departure_time"),
    ("arrival_time", "arrival_time"),
    ("coach_number", "coach_number"),
    ("seat_number", "seat_number"),
    ("travel_class", "travel_class"),
    ("passenger_status", "passenger_status"),
    ("booking_status", "booking_status"),
    ("platform_number", "platform_number"),
    ("delay_minutes", "delay_minutes"),
    ("is_cancelled", "is_cancelled"),
)


class JourneyRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_pnr(self, pnr: str, *, include_deleted: bool = True) -> Journey | None:
        statement = select(Journey).where(Journey.pnr == pnr)
        if not include_deleted:
            statement = statement.where(Journey.state != JourneyState.DELETED)
        return self.session.scalar(statement)

    def create_from_details(self, details: PNRDetails) -> Journey:
        journey = Journey(
            pnr=details.pnr,
            train_number=details.train_number,
            train_name=details.train_name,
            journey_date=details.journey_date,
            boarding_station=details.boarding_station,
            destination_station=details.destination_station,
            departure_time=details.departure_time,
            arrival_time=details.arrival_time,
            coach_number=details.coach_number,
            seat_number=details.seat_number,
            travel_class=details.travel_class,
            passenger_status=details.passenger_status,
            booking_status=details.booking_status,
            platform_number=details.platform_number,
            delay_minutes=details.delay_minutes,
            is_cancelled=details.is_cancelled,
            state=JourneyState.CANCELLED if details.is_cancelled else JourneyState.ACTIVE,
            raw_payload=details.raw_payload,
            last_fetched_at=utcnow(),
        )
        self.session.add(journey)
        return journey

    def apply_details(self, journey: Journey, details: PNRDetails) -> list[JourneyChange]:
        changes: list[JourneyChange] = []

        for model_field, details_field in TRACKED_FIELDS:
            old_value = getattr(journey, model_field)
            new_value = getattr(details, details_field)
            if _normalize_compare_value(old_value) != _normalize_compare_value(new_value):
                changes.append(
                    JourneyChange(
                        field_name=model_field,
                        old_value=_stringify_value(old_value),
                        new_value=_stringify_value(new_value),
                    )
                )
                setattr(journey, model_field, new_value)

        journey.raw_payload = details.raw_payload
        journey.last_fetched_at = utcnow()
        journey.updated_at = utcnow()

        if details.is_cancelled:
            journey.state = JourneyState.CANCELLED
        elif journey.state in {JourneyState.CANCELLED, JourneyState.DELETED}:
            journey.state = JourneyState.ACTIVE

        return changes

    def record_changes(self, journey: Journey, changes: list[JourneyChange]) -> None:
        for change in changes:
            self.session.add(
                JourneyUpdate(
                    journey_id=journey.id,
                    pnr=journey.pnr,
                    field_name=change.field_name,
                    old_value=change.old_value,
                    new_value=change.new_value,
                )
            )

    def list_active(self) -> list[Journey]:
        statement = (
            select(Journey)
            .where(Journey.state == JourneyState.ACTIVE)
            .order_by(asc(Journey.journey_date), asc(Journey.departure_time))
        )
        return list(self.session.scalars(statement))

    def list_between(self, start: date, end: date, *, active_only: bool = True) -> list[Journey]:
        statement = (
            select(Journey)
            .where(Journey.journey_date >= start, Journey.journey_date <= end)
            .where(Journey.state != JourneyState.DELETED)
            .order_by(asc(Journey.journey_date), asc(Journey.departure_time))
        )
        if active_only:
            statement = statement.where(Journey.state == JourneyState.ACTIVE)
        return list(self.session.scalars(statement))

    def list_upcoming(self, start: date, *, limit: int = 5) -> list[Journey]:
        statement = (
            select(Journey)
            .where(Journey.journey_date >= start)
            .where(Journey.state == JourneyState.ACTIVE)
            .order_by(asc(Journey.journey_date), asc(Journey.departure_time))
            .limit(limit)
        )
        return list(self.session.scalars(statement))

    def list_history(self, *, limit: int = 20) -> list[Journey]:
        statement = (
            select(Journey)
            .where(Journey.state == JourneyState.COMPLETED)
            .order_by(asc(Journey.journey_date), asc(Journey.departure_time))
            .limit(limit)
        )
        return list(self.session.scalars(statement))

    def mark_deleted(self, journey: Journey) -> None:
        journey.state = JourneyState.DELETED
        journey.updated_at = utcnow()

    def mark_completed(self, journey: Journey) -> None:
        journey.state = JourneyState.COMPLETED
        journey.updated_at = utcnow()

    def notification_exists(self, notification_type: NotificationType, dedupe_key: str) -> bool:
        statement = select(NotificationLog.id).where(
            NotificationLog.notification_type == notification_type,
            NotificationLog.dedupe_key == dedupe_key,
        )
        return self.session.scalar(statement) is not None

    def record_notification(
        self,
        notification_type: NotificationType,
        dedupe_key: str,
        *,
        journey: Journey | None = None,
        pnr: str | None = None,
    ) -> None:
        self.session.add(
            NotificationLog(
                journey_id=journey.id if journey else None,
                pnr=pnr or (journey.pnr if journey else None),
                notification_type=notification_type,
                dedupe_key=dedupe_key,
            )
        )


def _normalize_compare_value(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _stringify_value(value: Any) -> str | None:
    if value is None:
        return None
    return str(value)
