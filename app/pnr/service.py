import logging
import re
from datetime import timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.exceptions import InvalidPNRError, JourneyNotFoundError
from app.models import JourneyState
from app.pnr.providers.base import PNRProvider
from app.repositories import JourneyRepository
from app.schemas import AddJourneyResult, JourneyRead, PNRDetails, RefreshJourneyResult
from app.time_utils import journey_arrival_at, local_now

logger = logging.getLogger(__name__)
PNR_PATTERN = re.compile(r"^\d{10}$")


def validate_pnr(raw_pnr: str | None) -> str:
    pnr = (raw_pnr or "").strip()
    if not PNR_PATTERN.fullmatch(pnr):
        raise InvalidPNRError("A valid Indian Railways PNR must contain exactly 10 digits.")
    return pnr


class PNRService:
    def __init__(
        self,
        session_factory: sessionmaker,
        provider: PNRProvider,
        settings: Settings,
    ) -> None:
        self.session_factory = session_factory
        self.provider = provider
        self.settings = settings

    async def add_pnr(self, raw_pnr: str) -> AddJourneyResult:
        pnr = validate_pnr(raw_pnr)

        with self.session_factory() as session:
            repo = JourneyRepository(session)
            existing = repo.get_by_pnr(pnr)
            if existing and existing.state != JourneyState.DELETED:
                return AddJourneyResult(created=False, journey=JourneyRead.model_validate(existing))

        details = await self.provider.fetch(pnr)

        try:
            with self.session_factory() as session:
                repo = JourneyRepository(session)
                journey = repo.get_by_pnr(pnr)
                if journey and journey.state != JourneyState.DELETED:
                    return AddJourneyResult(created=False, journey=JourneyRead.model_validate(journey))
                if journey and journey.state == JourneyState.DELETED:
                    repo.apply_details(journey, details)
                else:
                    journey = repo.create_from_details(details)
                session.commit()
                return AddJourneyResult(created=True, journey=JourneyRead.model_validate(journey))
        except IntegrityError:
            logger.info("pnr_duplicate_race", extra={"pnr": pnr})
            with self.session_factory() as session:
                repo = JourneyRepository(session)
                journey = repo.get_by_pnr(pnr, include_deleted=False)
                if not journey:
                    raise
                return AddJourneyResult(created=False, journey=JourneyRead.model_validate(journey))

    def add_details(self, details: PNRDetails) -> AddJourneyResult:
        pnr = validate_pnr(details.pnr)

        with self.session_factory() as session:
            repo = JourneyRepository(session)
            journey = repo.get_by_pnr(pnr)
            if journey and journey.state != JourneyState.DELETED:
                return AddJourneyResult(created=False, journey=JourneyRead.model_validate(journey))
            if journey and journey.state == JourneyState.DELETED:
                repo.apply_details(journey, details)
            else:
                journey = repo.create_from_details(details)
            session.commit()
            return AddJourneyResult(created=True, journey=JourneyRead.model_validate(journey))

    async def refresh_pnr(self, raw_pnr: str) -> RefreshJourneyResult:
        pnr = validate_pnr(raw_pnr)

        with self.session_factory() as session:
            repo = JourneyRepository(session)
            journey = repo.get_by_pnr(pnr, include_deleted=False)
            if not journey:
                raise JourneyNotFoundError(f"PNR {pnr} is not being tracked.")

        details = await self.provider.fetch(pnr)

        with self.session_factory() as session:
            repo = JourneyRepository(session)
            journey = repo.get_by_pnr(pnr, include_deleted=False)
            if not journey:
                raise JourneyNotFoundError(f"PNR {pnr} is not being tracked.")

            changes = repo.apply_details(journey, details)
            repo.record_changes(journey, changes)
            session.commit()

            return RefreshJourneyResult(
                pnr=pnr,
                journey=JourneyRead.model_validate(journey),
                changes=changes,
            )

    def refresh_with_details(self, details: PNRDetails) -> RefreshJourneyResult:
        pnr = validate_pnr(details.pnr)
        with self.session_factory() as session:
            repo = JourneyRepository(session)
            journey = repo.get_by_pnr(pnr, include_deleted=False)
            if not journey:
                raise JourneyNotFoundError(f"PNR {pnr} is not being tracked.")

            changes = repo.apply_details(journey, details)
            repo.record_changes(journey, changes)
            session.commit()

            return RefreshJourneyResult(
                pnr=pnr,
                journey=JourneyRead.model_validate(journey),
                changes=changes,
            )

    async def refresh_active_journeys(self) -> list[RefreshJourneyResult]:
        with self.session_factory() as session:
            repo = JourneyRepository(session)
            pnrs = [journey.pnr for journey in repo.list_active()]

        results: list[RefreshJourneyResult] = []
        for pnr in pnrs:
            try:
                results.append(await self.refresh_pnr(pnr))
            except Exception as exc:
                logger.exception("journey_refresh_failed", extra={"pnr": pnr})
                results.append(RefreshJourneyResult(pnr=pnr, error=str(exc)))
        return results

    async def mark_completed_journeys(self) -> int:
        now = local_now(self.settings.scheduler_timezone)
        completed_count = 0

        with self.session_factory() as session:
            repo = JourneyRepository(session)
            for journey in repo.list_active():
                arrival_at = journey_arrival_at(
                    journey.journey_date,
                    journey.departure_time,
                    journey.arrival_time,
                    self.settings.scheduler_timezone,
                )
                completion_cutoff = arrival_at + timedelta(hours=self.settings.completion_grace_hours)
                if now >= completion_cutoff:
                    repo.mark_completed(journey)
                    completed_count += 1
            session.commit()

        if completed_count:
            logger.info("journeys_marked_completed", extra={"journey_id": completed_count})
        return completed_count

    def get_pnr(self, raw_pnr: str) -> JourneyRead:
        pnr = validate_pnr(raw_pnr)
        with self.session_factory() as session:
            repo = JourneyRepository(session)
            journey = repo.get_by_pnr(pnr, include_deleted=False)
            if not journey:
                raise JourneyNotFoundError(f"PNR {pnr} is not being tracked.")
            return JourneyRead.model_validate(journey)

    def find_existing_journey(self, raw_pnr: str) -> JourneyRead | None:
        pnr = validate_pnr(raw_pnr)
        with self.session_factory() as session:
            repo = JourneyRepository(session)
            journey = repo.get_by_pnr(pnr, include_deleted=False)
            return JourneyRead.model_validate(journey) if journey else None

    def next_journey(self) -> JourneyRead | None:
        today = local_now(self.settings.scheduler_timezone).date()
        with self.session_factory() as session:
            repo = JourneyRepository(session)
            journeys = repo.list_upcoming(today, limit=1)
            return JourneyRead.model_validate(journeys[0]) if journeys else None

    def today_journeys(self) -> list[JourneyRead]:
        today = local_now(self.settings.scheduler_timezone).date()
        return self.journeys_between(today, today)

    def upcoming_journeys(self, *, limit: int = 5) -> list[JourneyRead]:
        today = local_now(self.settings.scheduler_timezone).date()
        with self.session_factory() as session:
            repo = JourneyRepository(session)
            return [JourneyRead.model_validate(journey) for journey in repo.list_upcoming(today, limit=limit)]

    def week_journeys(self) -> list[JourneyRead]:
        today = local_now(self.settings.scheduler_timezone).date()
        return self.journeys_between(today, today + timedelta(days=7))

    def month_journeys(self) -> list[JourneyRead]:
        today = local_now(self.settings.scheduler_timezone).date()
        return self.journeys_between(today, today + timedelta(days=30))

    def journeys_between(self, start, end) -> list[JourneyRead]:
        with self.session_factory() as session:
            repo = JourneyRepository(session)
            return [
                JourneyRead.model_validate(journey)
                for journey in repo.list_between(start, end, active_only=True)
            ]

    def history(self, *, limit: int = 20) -> list[JourneyRead]:
        with self.session_factory() as session:
            repo = JourneyRepository(session)
            return [JourneyRead.model_validate(journey) for journey in repo.list_history(limit=limit)]

    def dashboard(self) -> dict:
        today = local_now(self.settings.scheduler_timezone).date()
        with self.session_factory() as session:
            repo = JourneyRepository(session)
            active = repo.list_active()
            today_count = len(repo.list_between(today, today, active_only=True))
            upcoming = repo.list_upcoming(today, limit=5)

        return {
            "active_journeys": len(active),
            "today_journeys": today_count,
            "upcoming_journeys": len(upcoming),
            "next_journey": JourneyRead.model_validate(upcoming[0]) if upcoming else None,
        }

    def delete_pnr(self, raw_pnr: str) -> JourneyRead:
        pnr = validate_pnr(raw_pnr)
        with self.session_factory() as session:
            repo = JourneyRepository(session)
            journey = repo.get_by_pnr(pnr, include_deleted=False)
            if not journey:
                raise JourneyNotFoundError(f"PNR {pnr} is not being tracked.")
            snapshot = JourneyRead.model_validate(journey)
            repo.mark_deleted(journey)
            session.commit()
            return snapshot
