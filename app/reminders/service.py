import logging
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.models import NotificationType
from app.repositories import JourneyRepository
from app.schemas import JourneyRead
from app.telegram.formatters import (
    format_morning_summary,
    format_one_day_reminder,
    format_thirty_minute_reminder,
    format_two_hour_reminder,
)
from app.time_utils import journey_departure_at, local_now

logger = logging.getLogger(__name__)


class ReminderService:
    def __init__(self, session_factory: sessionmaker, notifier, settings: Settings) -> None:
        self.session_factory = session_factory
        self.notifier = notifier
        self.settings = settings

    async def send_due_reminders(self) -> int:
        now = local_now(self.settings.scheduler_timezone)
        due = self._collect_due_reminders(now)
        sent_count = 0

        for pnr, notification_type, dedupe_key, text in due:
            if await self.notifier.send_message(text):
                self._record_notification(pnr, notification_type, dedupe_key)
                sent_count += 1

        if sent_count:
            logger.info("journey_reminders_sent")
        return sent_count

    async def send_morning_summary(self) -> bool:
        today = local_now(self.settings.scheduler_timezone).date()
        dedupe_key = today.isoformat()

        with self.session_factory() as session:
            repo = JourneyRepository(session)
            if repo.notification_exists(NotificationType.MORNING_SUMMARY, dedupe_key):
                return False
            journeys = [JourneyRead.model_validate(journey) for journey in repo.list_between(today, today)]

        text = format_morning_summary(journeys)
        if not await self.notifier.send_message(text):
            return False

        with self.session_factory() as session:
            repo = JourneyRepository(session)
            try:
                repo.record_notification(NotificationType.MORNING_SUMMARY, dedupe_key)
                session.commit()
            except IntegrityError:
                session.rollback()
                return False

        logger.info("morning_summary_sent")
        return True

    def _collect_due_reminders(
        self,
        now: datetime,
    ) -> list[tuple[str, NotificationType, str, str]]:
        due: list[tuple[str, NotificationType, str, str]] = []

        with self.session_factory() as session:
            repo = JourneyRepository(session)
            for journey in repo.list_active():
                journey_read = JourneyRead.model_validate(journey)
                departure_at = journey_departure_at(
                    journey.journey_date,
                    journey.departure_time,
                    self.settings.scheduler_timezone,
                )

                reminder = self._pick_due_reminder(now, departure_at, journey_read)
                if not reminder:
                    continue

                notification_type, text = reminder
                dedupe_key = f"{journey.pnr}:{departure_at.isoformat()}"
                if repo.notification_exists(notification_type, dedupe_key):
                    continue

                due.append((journey.pnr, notification_type, dedupe_key, text))

        return due

    def _pick_due_reminder(
        self,
        now: datetime,
        departure_at: datetime,
        journey: JourneyRead,
    ) -> tuple[NotificationType, str] | None:
        if departure_at - timedelta(days=1) <= now < departure_at - timedelta(hours=2):
            return NotificationType.ONE_DAY_BEFORE, format_one_day_reminder(journey)

        if departure_at - timedelta(hours=2) <= now < departure_at - timedelta(minutes=30):
            return NotificationType.TWO_HOURS_BEFORE, format_two_hour_reminder(journey)

        if departure_at - timedelta(minutes=30) <= now < departure_at:
            return NotificationType.THIRTY_MINUTES_BEFORE, format_thirty_minute_reminder(journey)

        return None

    def _record_notification(
        self,
        pnr: str,
        notification_type: NotificationType,
        dedupe_key: str,
    ) -> None:
        with self.session_factory() as session:
            repo = JourneyRepository(session)
            journey = repo.get_by_pnr(pnr, include_deleted=False)
            try:
                repo.record_notification(notification_type, dedupe_key, journey=journey, pnr=pnr)
                session.commit()
            except IntegrityError:
                session.rollback()
