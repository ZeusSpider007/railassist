import logging
import re
from datetime import time
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.config import Settings
from app.exceptions import PNRNotFoundError, PNRProviderError
from app.pnr.providers.http import _parse_date, _parse_time
from app.schemas import PNRDetails

logger = logging.getLogger(__name__)


class IndianRailAPIProvider:
    def __init__(self, settings: Settings) -> None:
        if not settings.indianrailapi_key:
            raise PNRProviderError("INDIANRAILAPI_KEY is required when PNR_PROVIDER=indianrailapi.")

        self.settings = settings
        self.api_key = settings.indianrailapi_key
        self.base_url = settings.indianrailapi_base_url.rstrip("/")

    async def fetch(self, pnr: str) -> PNRDetails:
        pnr_payload = await self._get_pnr_payload(pnr)
        details = await self._parse_pnr_payload(pnr, pnr_payload)
        return details

    @retry(
        reraise=True,
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        retry=retry_if_exception_type(httpx.HTTPError),
    )
    async def _get_json(self, url: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.settings.pnr_http_timeout_seconds) as client:
            response = await client.get(url)
        if response.status_code == 404:
            raise PNRNotFoundError("PNR was not found by IndianRailAPI.")
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise PNRProviderError("IndianRailAPI returned an unsupported response shape.")
        return payload

    async def _get_pnr_payload(self, pnr: str) -> dict[str, Any]:
        url = f"{self.base_url}/PNRCheck/apikey/{self.api_key}/PNRNumber/{pnr}/Route/1/"
        return await self._get_json(url)

    async def _get_schedule_payload(self, train_number: str) -> dict[str, Any] | None:
        url = f"{self.base_url}/TrainSchedule/apikey/{self.api_key}/TrainNumber/{train_number}/"
        try:
            return await self._get_json(url)
        except Exception:
            logger.exception("indianrailapi_schedule_lookup_failed")
            return None

    async def _parse_pnr_payload(self, pnr: str, payload: dict[str, Any]) -> PNRDetails:
        status = str(payload.get("Status") or payload.get("status") or "").upper()
        response_code = str(payload.get("ResponseCode") or payload.get("responseCode") or "")
        if status not in {"SUCCESS", "OK"} and response_code not in {"200", "201"}:
            message = payload.get("Message") or payload.get("message") or "IndianRailAPI PNR lookup failed."
            if response_code == "404":
                raise PNRNotFoundError(str(message))
            raise PNRProviderError(str(message))

        train_number = _string(payload.get("TrainNumber"))
        train_name = _string(payload.get("TrainName"))
        journey_date = _parse_date(payload.get("JourneyDate"))
        boarding_station = _string(payload.get("From"))
        destination_station = _string(payload.get("To"))
        passengers = _passengers(payload)

        coach_number, seat_number, current_status = _extract_current_status(passengers)
        passenger_status = _join_values(passengers, ("BookingStatus", "bookingStatus"))
        travel_class = _string(payload.get("JourneyClass") or payload.get("Class"))

        if not train_number or not train_name or not journey_date or not boarding_station or not destination_station:
            raise PNRProviderError("IndianRailAPI response is missing required PNR fields.")

        departure_time, arrival_time = await self._station_times(
            train_number,
            boarding_station,
            destination_station,
        )
        if not departure_time or not arrival_time:
            raise PNRProviderError(
                "IndianRailAPI PNR response did not include timings and TrainSchedule enrichment failed."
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
            booking_status=current_status,
            platform_number=None,
            delay_minutes=None,
            is_cancelled=False,
            raw_payload=payload,
        )

    async def _station_times(
        self,
        train_number: str,
        boarding_station: str,
        destination_station: str,
    ) -> tuple[time | None, time | None]:
        schedule = await self._get_schedule_payload(train_number)
        if not schedule:
            return None, None

        route = schedule.get("Route") or schedule.get("route") or []
        if not isinstance(route, list):
            return None, None

        boarding = _find_station(route, boarding_station)
        destination = _find_station(route, destination_station)
        if not boarding or not destination:
            return None, None

        departure_time = _parse_time(
            boarding.get("DepartureTime") or boarding.get("departureTime") or boarding.get("Departure")
        )
        arrival_time = _parse_time(
            destination.get("ArrivalTime") or destination.get("arrivalTime") or destination.get("Arrival")
        )
        return departure_time, arrival_time


def _passengers(payload: dict[str, Any]) -> list[dict[str, Any]]:
    value = payload.get("Passangers") or payload.get("Passengers") or payload.get("PassengerStatus") or []
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _extract_current_status(passengers: list[dict[str, Any]]) -> tuple[str | None, str | None, str | None]:
    statuses = [
        _string(passenger.get("CurrentStatus") or passenger.get("currentStatus"))
        for passenger in passengers
    ]
    statuses = [status for status in statuses if status]
    if not statuses:
        return None, None, None

    coach_values: list[str] = []
    seat_values: list[str] = []
    for status in statuses:
        coach, seat = _coach_and_seat_from_status(status)
        if coach and coach not in coach_values:
            coach_values.append(coach)
        if seat and seat not in seat_values:
            seat_values.append(seat)

    return (
        ", ".join(coach_values) if coach_values else None,
        ", ".join(seat_values) if seat_values else None,
        ", ".join(statuses),
    )


def _coach_and_seat_from_status(status: str) -> tuple[str | None, str | None]:
    parts = [part.strip() for part in re.split(r"[/,]", status) if part.strip()]
    if len(parts) >= 3 and parts[0].upper().startswith("CNF"):
        return parts[1], parts[2]
    if len(parts) >= 2 and re.search(r"\d", parts[-1]):
        return parts[-2], parts[-1]
    return None, None


def _find_station(route: list[Any], station: str) -> dict[str, Any] | None:
    wanted = _normalize_station(station)
    for item in route:
        if not isinstance(item, dict):
            continue
        station_code = _normalize_station(str(item.get("StationCode") or ""))
        station_name = _normalize_station(str(item.get("StationName") or ""))
        if wanted in {station_code, station_name} or station_code in wanted or station_name in wanted:
            return item
    return None


def _normalize_station(value: str) -> str:
    value = re.sub(r"\[[A-Z0-9]+\]", "", value.upper())
    return re.sub(r"[^A-Z0-9]", "", value)


def _join_values(passengers: list[dict[str, Any]], keys: tuple[str, ...]) -> str | None:
    values: list[str] = []
    for passenger in passengers:
        for key in keys:
            value = _string(passenger.get(key))
            if value and value not in values:
                values.append(value)
    return ", ".join(values) if values else None


def _string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
