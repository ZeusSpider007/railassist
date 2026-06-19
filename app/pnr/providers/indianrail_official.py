import re
import secrets
from dataclasses import dataclass
from datetime import datetime, time, timezone
from typing import Any

import httpx

from app.config import Settings
from app.exceptions import PNRNotFoundError, PNRProviderError
from app.pnr.providers.http import _parse_time
from app.schemas import PNRDetails

PNR_PAGE = "https://www.indianrail.gov.in/enquiry/PNR/PnrEnquiry.html?locale=en"
CAPTCHA_URL = "https://www.indianrail.gov.in/enquiry/captchaDraw.png"
API_URL = "https://www.indianrail.gov.in/enquiry/CommonCaptcha"


@dataclass
class CaptchaChallenge:
    session_id: str
    pnr: str
    image_bytes: bytes


@dataclass
class StoredChallenge:
    pnr: str
    cookies: httpx.Cookies
    created_at: datetime


class IndianRailOfficialProvider:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._challenges: dict[str, StoredChallenge] = {}

    async def fetch(self, pnr: str) -> PNRDetails:
        raise PNRProviderError(
            "The official Indian Railways provider requires a manual captcha. "
            "Add the PNR through Telegram so the bot can show the captcha."
        )

    async def start_challenge(self, pnr: str) -> CaptchaChallenge:
        cookies = httpx.Cookies()
        async with self._client(cookies) as client:
            await client.get(PNR_PAGE)
            response = await client.get(
                f"{CAPTCHA_URL}?{int(datetime.now(timezone.utc).timestamp() * 1000)}",
                headers={"Accept": "image/png,image/*;q=0.9"},
            )
            response.raise_for_status()

        session_id = secrets.token_urlsafe(24)
        self._challenges[session_id] = StoredChallenge(
            pnr=pnr,
            cookies=cookies,
            created_at=datetime.now(timezone.utc),
        )
        return CaptchaChallenge(session_id=session_id, pnr=pnr, image_bytes=response.content)

    async def complete_challenge(self, session_id: str, captcha_answer: str) -> PNRDetails:
        challenge = self._challenges.pop(session_id, None)
        if not challenge:
            raise PNRProviderError("Captcha session expired. Please send the PNR again.")

        params = {
            "inputCaptcha": captcha_answer.strip(),
            "inputPnrNo": challenge.pnr,
            "inputPage": "PNR",
            "facnam": "PNR",
            "language": "en",
        }
        async with self._client(challenge.cookies) as client:
            response = await client.get(API_URL, params=params)
            response.raise_for_status()

        payload = response.json()
        if not isinstance(payload, dict):
            raise PNRProviderError("Indian Railways returned an unsupported response shape.")

        error_message = str(payload.get("errorMessage") or "").strip()
        if error_message:
            if "captcha" in error_message.lower():
                raise PNRProviderError("Captcha was incorrect. Please send the PNR again.")
            if "not found" in error_message.lower() or "invalid" in error_message.lower():
                raise PNRNotFoundError(error_message)
            raise PNRProviderError(error_message)

        if payload.get("flag") == "NO":
            raise PNRProviderError("Captcha was incorrect. Please send the PNR again.")

        return self._parse_payload(challenge.pnr, payload)

    def _client(self, cookies: httpx.Cookies) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            cookies=cookies,
            timeout=self.settings.pnr_http_timeout_seconds,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/137.0.0.0 Safari/537.36"
                ),
                "Accept": "*/*",
                "Accept-Language": "en-US,en;q=0.9",
                "X-Requested-With": "XMLHttpRequest",
                "Referer": PNR_PAGE,
                "Origin": "https://www.indianrail.gov.in",
            },
        )

    def _parse_payload(self, pnr: str, payload: dict[str, Any]) -> PNRDetails:
        train_number = _string(payload.get("trainNumber"))
        train_name = _string(payload.get("trainName"))
        journey_date = _parse_official_date(payload.get("dateOfJourney"))
        boarding_station = _string(payload.get("boardingPoint") or payload.get("sourceStation"))
        destination_station = _string(payload.get("reservationUpto") or payload.get("destinationStation"))

        if not train_number or not train_name or not journey_date or not boarding_station or not destination_station:
            raise PNRProviderError("Indian Railways response is missing required PNR fields.")

        passengers = payload.get("passengerList") if isinstance(payload.get("passengerList"), list) else []
        coach_number = _join_values(passengers, ("currentCoachId",))
        seat_number = _join_values(passengers, ("currentBerthNo", "bookingBerthNo"))
        passenger_status = _join_passenger_status(passengers, "booking")
        booking_status = _join_passenger_status(passengers, "current")

        departure_time = _extract_time(
            payload,
            ("departureTime", "scheduledDeparture", "boardingTime", "deptTime"),
        )
        arrival_time = _extract_time(
            payload,
            ("arrivalTime", "scheduledArrival", "destinationArrivalTime", "arrTime"),
        )

        return PNRDetails(
            pnr=pnr,
            train_number=train_number,
            train_name=train_name,
            journey_date=journey_date,
            boarding_station=boarding_station,
            destination_station=destination_station,
            departure_time=departure_time or time(0, 0),
            arrival_time=arrival_time or time(0, 0),
            coach_number=coach_number,
            seat_number=seat_number,
            travel_class=_string(payload.get("journeyClass")),
            passenger_status=passenger_status,
            booking_status=booking_status,
            platform_number=None,
            delay_minutes=None,
            is_cancelled=False,
            raw_payload=payload,
        )


def _parse_official_date(value: Any):
    if isinstance(value, (int, float)):
        timestamp = value / 1000 if value > 10_000_000_000 else value
        return datetime.fromtimestamp(timestamp, tz=timezone.utc).date()
    if isinstance(value, str) and value.strip().isdigit():
        return _parse_official_date(int(value.strip()))
    if isinstance(value, str):
        text = value.strip()
        for date_format in ("%d-%b-%Y", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(text, date_format).date()
            except ValueError:
                continue
    return None


def _extract_time(payload: dict[str, Any], keys: tuple[str, ...]) -> time | None:
    for key in keys:
        parsed = _parse_time(payload.get(key))
        if parsed:
            return parsed
    return None


def _join_values(passengers: list[Any], keys: tuple[str, ...]) -> str | None:
    values: list[str] = []
    for passenger in passengers:
        if not isinstance(passenger, dict):
            continue
        for key in keys:
            value = _string(passenger.get(key))
            if value and value not in values:
                values.append(value)
    return ", ".join(values) if values else None


def _join_passenger_status(passengers: list[Any], status_type: str) -> str | None:
    values: list[str] = []
    detail_key = f"{status_type}StatusDetails"
    status_key = f"{status_type}Status"
    berth_key = f"{status_type}BerthNo"

    for passenger in passengers:
        if not isinstance(passenger, dict):
            continue
        detail = _string(passenger.get(detail_key))
        if detail:
            value = detail
        else:
            status = _string(passenger.get(status_key))
            berth = _string(passenger.get(berth_key))
            value = "/".join(part for part in (status, berth) if part)

        coach = _string(passenger.get("currentCoachId")) if status_type == "current" else None
        value_parts = {part.strip().upper() for part in re.split(r"[/,]", value or "")}
        if coach and value and coach.upper() not in value_parts:
            value = f"{coach}/{value}"

        if value and value not in values:
            values.append(value)

    return ", ".join(values) if values else None


def _string(value: Any) -> str | None:
    if value is None:
        return None
    text = re.sub(r"\s+", " ", str(value)).strip()
    return text or None
