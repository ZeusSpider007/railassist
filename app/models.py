import enum
from datetime import date, datetime, time

from sqlalchemy import Boolean, Date, DateTime, Enum, ForeignKey, Integer, JSON, String, Text, Time, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.time_utils import utcnow


class JourneyState(str, enum.Enum):
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    DELETED = "deleted"


class NotificationType(str, enum.Enum):
    ONE_DAY_BEFORE = "one_day_before"
    TWO_HOURS_BEFORE = "two_hours_before"
    THIRTY_MINUTES_BEFORE = "thirty_minutes_before"
    MORNING_SUMMARY = "morning_summary"


class Journey(Base):
    __tablename__ = "journeys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pnr: Mapped[str] = mapped_column(String(10), unique=True, index=True, nullable=False)

    train_number: Mapped[str] = mapped_column(String(20), nullable=False)
    train_name: Mapped[str] = mapped_column(String(120), nullable=False)
    journey_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    boarding_station: Mapped[str] = mapped_column(String(120), nullable=False)
    destination_station: Mapped[str] = mapped_column(String(120), nullable=False)
    departure_time: Mapped[time] = mapped_column(Time, nullable=False)
    arrival_time: Mapped[time] = mapped_column(Time, nullable=False)

    coach_number: Mapped[str | None] = mapped_column(String(40), nullable=True)
    seat_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    travel_class: Mapped[str | None] = mapped_column(String(40), nullable=True)
    passenger_status: Mapped[str | None] = mapped_column(String(160), nullable=True)
    booking_status: Mapped[str | None] = mapped_column(String(160), nullable=True)
    platform_number: Mapped[str | None] = mapped_column(String(40), nullable=True)
    delay_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)

    is_cancelled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    state: Mapped[JourneyState] = mapped_column(
        Enum(JourneyState),
        default=JourneyState.ACTIVE,
        index=True,
        nullable=False,
    )

    raw_payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    last_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )

    updates: Mapped[list["JourneyUpdate"]] = relationship(
        back_populates="journey",
        cascade="all, delete-orphan",
    )
    notifications: Mapped[list["NotificationLog"]] = relationship(
        back_populates="journey",
        cascade="all, delete-orphan",
    )


class JourneyUpdate(Base):
    __tablename__ = "journey_updates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    journey_id: Mapped[int] = mapped_column(ForeignKey("journeys.id"), index=True, nullable=False)
    pnr: Mapped[str] = mapped_column(String(10), index=True, nullable=False)
    field_name: Mapped[str] = mapped_column(String(80), nullable=False)
    old_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    journey: Mapped[Journey] = relationship(back_populates="updates")


class NotificationLog(Base):
    __tablename__ = "notification_logs"
    __table_args__ = (
        UniqueConstraint("notification_type", "dedupe_key", name="uq_notification_type_dedupe"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    journey_id: Mapped[int | None] = mapped_column(ForeignKey("journeys.id"), index=True, nullable=True)
    pnr: Mapped[str | None] = mapped_column(String(10), index=True, nullable=True)
    notification_type: Mapped[NotificationType] = mapped_column(Enum(NotificationType), nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(160), nullable=False)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    journey: Mapped[Journey | None] = relationship(back_populates="notifications")
