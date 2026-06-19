from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def get_timezone(name: str) -> ZoneInfo:
    return ZoneInfo(name)


def local_now(timezone_name: str) -> datetime:
    return datetime.now(get_timezone(timezone_name))


def combine_local(journey_date: date, journey_time: time, timezone_name: str) -> datetime:
    return datetime.combine(journey_date, journey_time, tzinfo=get_timezone(timezone_name))


def journey_departure_at(
    journey_date: date,
    departure_time: time,
    timezone_name: str,
) -> datetime:
    return combine_local(journey_date, departure_time, timezone_name)


def journey_arrival_at(
    journey_date: date,
    departure_time: time,
    arrival_time: time,
    timezone_name: str,
) -> datetime:
    departure_at = journey_departure_at(journey_date, departure_time, timezone_name)
    arrival_at = combine_local(journey_date, arrival_time, timezone_name)
    if arrival_at < departure_at:
        arrival_at += timedelta(days=1)
    return arrival_at
