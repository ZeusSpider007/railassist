import json
import logging
import re
from datetime import date, datetime, time
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.config import Settings
from app.exceptions import PNRNotFoundError, PNRProviderError
from app.schemas import PNRDetails

logger = logging.getLogger(__name__)

DATE_FORMATS = (
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%d.%m.%Y",
    "%d-%b-%Y",
    "%d %b %Y",
    "%d %B %Y",
    "%b %d %Y",
    "%B %d %Y",
)

TIME_FORMATS = (
    "%H:%M",
    "%H:%M:%S",
    "%I:%M %p",
    "%I:%M%p",
    "%I.%M %p",
    "%I.%M%p",
)


class HTTPPNRProvider:
    def __init__(self, settings: Settings) -> None:
        if not settings.pnr_http_endpoint:
            raise PNRProviderError("PNR_HTTP_ENDPOINT is required when PNR_PROVIDER=http.")

        self.settings = settings
        self.endpoint = settings.pnr_http_endpoint
        self.headers = self._parse_headers(settings.pnr_http_headers_json)

    async def fetch(self, pnr: str) -> PNRDetails:
        payload = await self._request(pnr)
        return self._parse_payload(pnr, payload)

    @retry(
        reraise=True,
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        retry=retry_if_exception_type(httpx.HTTPError),
    )
    async def _request(self, pnr: str) -> dict[str, Any]:
        url = self.endpoint.format(pnr=pnr) if "{pnr}" in self.endpoint else self.endpoint
        params: dict[str, str] = {}
        body: dict[str, str] = {}

        if "{pnr}" not in self.endpoint:
            if self.settings.pnr_http_method == "GET":
                params[self.settings.pnr_http_pnr_param] = pnr
            else:
                body[self.settings.pnr_http_pnr_param] = pnr

        async with httpx.AsyncClient(timeout=self.settings.pnr_http_timeout_seconds) as client:
            if self.settings.pnr_http_method == "GET":
                response = await client.get(url, params=params, headers=self.headers)
            else:
                response = await client.post(url, json=body, headers=self.headers)

        if response.status_code == 404:
            raise PNRNotFoundError(f"PNR {pnr} was not found by the HTTP provider.")

        response.raise_for_status()
        try:
            payload = response.json()
        except ValueError as exc:
            raise PNRProviderError("PNR provider returned non-JSON response.") from exc

        if not isinstance(payload, dict):
            raise PNRProviderError("PNR provider returned an unsupported response shape.")

        return payload

    def _parse_headers(self, headers_json: str) -> dict[str, str]:
        try:
            parsed = json.loads(headers_json or "{}")
        except json.JSONDecodeError as exc:
            raise PNRProviderError("PNR_HTTP_HEADERS_JSON must be valid JSON.") from exc

        if not isinstance(parsed, dict):
            raise PNRProviderError("PNR_HTTP_HEADERS_JSON must decode to an object.")

        return {str(key): str(value) for key, value in parsed.items()}

    def _parse_payload(self, pnr: str, payload: dict[str, Any]) -> PNRDetails:
        if self._looks_like_not_found(payload):
            raise PNRNotFoundError(f"PNR {pnr} was not found by the HTTP provider.")

        passengers = _find_list(payload, ("passengerList", "passengers", "passengerStatus", "PassengerStatus"))

        train_number = _string(_deep_pick(payload, ("trainNumber", "trainNo", "train_number", "TrainNo")))
        train_name = _string(_deep_pick(payload, ("trainName", "train_name", "TrainName")))
        journey_date = _parse_date(
            _deep_pick(payload, ("journeyDate", "dateOfJourney", "doj", "bookingDate", "JourneyDate"))
        )
        boarding_station = _string(
            _deep_pick(
                payload,
                (
                    "boardingStation",
                    "boardingPoint",
                    "boarding_station",
                    "from",
                    "source",
                    "sourceStation",
                ),
            )
        )
        destination_station = _string(
            _deep_pick(
                payload,
                (
                    "destinationStation",
                    "destination",
                    "to",
                    "toStation",
                    "reservationUpto",
                    "reservationUptoName",
                ),
            )
        )
        departure_time = _parse_time(
            _deep_pick(payload, ("departureTime", "departure", "scheduledDeparture", "departTime", "deptTime"))
        )
        arrival_time = _parse_time(
            _deep_pick(payload, ("arrivalTime", "arrival", "scheduledArrival", "arrTime"))
        )

        coach_number = _string(
            _deep_pick(payload, ("coach", "coachNumber", "coachNo", "currentCoach"))
        ) or _join_passenger_values(passengers, ("coach", "coachNumber", "currentCoach"))
        seat_number = _string(
            _deep_pick(payload, ("seat", "seatNumber", "berth", "berthNo", "currentBerthNo"))
        ) or _join_passenger_values(passengers, ("seat", "seatNumber", "berth", "berthNo", "currentBerthNo"))
        travel_class = _string(
            _deep_pick(payload, ("class", "journeyClass", "classOfTravel", "travelClass", "quota"))
        )
        passenger_status = _string(
            _deep_pick(payload, ("passengerStatus", "bookingStatus", "bookedStatus"))
        ) or _join_passenger_values(passengers, ("bookingStatus", "bookedStatus"))
        booking_status = _string(
            _deep_pick(payload, ("currentStatus", "currentBookingStatus", "ticketStatus", "pnrStatus"))
        ) or _join_passenger_values(passengers, ("currentStatus", "currentBookingStatus", "status"))
        platform_number = _string(
            _deep_pick(payload, ("platform", "platformNumber", "platformNo"))
        )
        delay_minutes = _parse_delay_minutes(_deep_pick(payload, ("delayMinutes", "delay", "lateBy")))
        is_cancelled = _parse_bool(_deep_pick(payload, ("isCancelled", "cancelled", "trainCancelled")))

        missing = {
            "train_number": train_number,
            "train_name": train_name,
            "journey_date": journey_date,
            "boarding_station": boarding_station,
            "destination_station": destination_station,
            "departure_time": departure_time,
            "arrival_time": arrival_time,
        }
        missing_fields = [field for field, value in missing.items() if value in (None, "")]
        if missing_fields:
            raise PNRProviderError(
                "PNR provider response is missing required fields: "
                + ", ".join(sorted(missing_fields))
            )

        return PNRDetails(
            pnr=pnr,
            train_number=train_number,
            train_name=train_name,
            journey_date=journey_date,
            boarding_station=boarding_station,
            destination_station=destination_station,
            departure_time=departure_time,
            arrival_time=arrival_time,
            coach_number=coach_number,
            seat_number=seat_number,
            travel_class=travel_class,
            passenger_status=passenger_status,
            booking_status=booking_status,
            platform_number=platform_number,
            delay_minutes=delay_minutes,
            is_cancelled=is_cancelled,
            raw_payload=payload,
        )

    def _looks_like_not_found(self, payload: dict[str, Any]) -> bool:
        status = str(_deep_pick(payload, ("success", "ok", "status")) or "").lower()
        message = str(_deep_pick(payload, ("message", "error", "errorMessage")) or "").lower()
        return status in {"false", "failed", "failure", "not_found"} or "not found" in message


def _normalize_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def _deep_pick(data: Any, keys: tuple[str, ...]) -> Any:
    if isinstance(data, dict):
        normalized = {_normalize_key(str(key)): value for key, value in data.items()}
        for key in keys:
            normalized_key = _normalize_key(key)
            if normalized_key in normalized:
                return normalized[normalized_key]
        for value in data.values():
            found = _deep_pick(value, keys)
            if found not in (None, ""):
                return found

    if isinstance(data, list):
        for item in data:
            found = _deep_pick(item, keys)
            if found not in (None, ""):
                return found

    return None


def _find_list(data: Any, keys: tuple[str, ...]) -> list[dict[str, Any]]:
    wanted = {_normalize_key(key) for key in keys}

    if isinstance(data, dict):
        for key, value in data.items():
            if _normalize_key(str(key)) in wanted and isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
        for value in data.values():
            found = _find_list(value, keys)
            if found:
                return found

    if isinstance(data, list):
        for item in data:
            found = _find_list(item, keys)
            if found:
                return found

    return []


def _join_passenger_values(passengers: list[dict[str, Any]], keys: tuple[str, ...]) -> str | None:
    values: list[str] = []
    for passenger in passengers:
        value = _string(_deep_pick(passenger, keys))
        if value and value not in values:
            values.append(value)
    return ", ".join(values) if values else None


def _string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _parse_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if value is None:
        return None

    text = str(value).strip().replace(",", "")
    if not text:
        return None

    try:
        return datetime.fromisoformat(text[:10]).date()
    except ValueError:
        pass

    for date_format in DATE_FORMATS:
        try:
            return datetime.strptime(text, date_format).date()
        except ValueError:
            continue
    return None


def _parse_time(value: Any) -> time | None:
    if isinstance(value, datetime):
        return value.time().replace(microsecond=0)
    if isinstance(value, time):
        return value.replace(microsecond=0)
    if value is None:
        return None

    text = str(value).strip().upper().replace(".", ":")
    if not text:
        return None

    try:
        return datetime.fromisoformat(text).time().replace(microsecond=0)
    except ValueError:
        pass

    for time_format in TIME_FORMATS:
        try:
            return datetime.strptime(text, time_format).time()
        except ValueError:
            continue
    return None


def _parse_delay_minutes(value: Any) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, int):
        return value
    match = re.search(r"-?\d+", str(value))
    return int(match.group()) if match else None


def _parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "y", "cancelled", "canceled"}
