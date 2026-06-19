from datetime import date

from app.schemas import JourneyChange, JourneyRead, RefreshJourneyResult
from app.time_utils import local_now

INVALID_PNR_MESSAGE = (
    "❌ Invalid PNR number.\n\n"
    "A valid Indian Railways PNR must contain exactly 10 digits."
)


def format_journey_added(journey: JourneyRead) -> str:
    return (
        "🚆 Journey Added Successfully\n\n"
        f"Train: {journey.train_name} ({journey.train_number})\n\n"
        f"Date: {_format_date(journey.journey_date)}\n\n"
        f"From: {journey.boarding_station}\n\n"
        f"To: {journey.destination_station}\n\n"
        f"Departure: {_format_time(journey.departure_time)}\n\n"
        f"Arrival: {_format_time(journey.arrival_time)}\n\n"
        f"Coach: {_value(journey.coach_number)}\n\n"
        f"Seat: {_value(journey.seat_number)}\n\n"
        f"PNR: {journey.pnr}\n\n"
        "Tracking Enabled ✅"
    )


def format_duplicate_journey(journey: JourneyRead) -> str:
    return (
        "⚠️ This PNR is already being tracked.\n\n"
        f"Train: {journey.train_name} ({journey.train_number})\n"
        f"Journey Date: {_format_date(journey.journey_date)}\n\n"
        f"From: {journey.boarding_station}\n"
        f"To: {journey.destination_station}\n\n"
        f"Coach: {_value(journey.coach_number)}\n"
        f"Seat: {_value(journey.seat_number)}"
    )


def format_journey_details(journey: JourneyRead, *, title: str = "🚆 Journey Details") -> str:
    return (
        f"{title}\n\n"
        f"Train: {journey.train_name} ({journey.train_number})\n"
        f"Date: {_format_date(journey.journey_date)}\n"
        f"From: {journey.boarding_station}\n"
        f"To: {journey.destination_station}\n"
        f"Departure: {_format_time(journey.departure_time)}\n"
        f"Arrival: {_format_time(journey.arrival_time)}\n"
        f"Coach: {_value(journey.coach_number)}\n"
        f"Seat: {_value(journey.seat_number)}\n"
        f"Class: {_value(journey.travel_class)}\n"
        f"Passenger Status: {_value(journey.passenger_status)}\n"
        f"Current Status: {_value(journey.booking_status)}\n"
        f"Platform: {_value(journey.platform_number)}\n"
        f"PNR: {journey.pnr}"
    )


def format_journey_list(title: str, journeys: list[JourneyRead]) -> str:
    if not journeys:
        return f"{title}\n\nNo journeys found."

    parts = [title]
    for journey in journeys:
        parts.append(
            "\n"
            f"{journey.train_name} ({journey.train_number})\n"
            f"{_format_date(journey.journey_date)} · {_format_time(journey.departure_time)}\n"
            f"{journey.boarding_station} → {journey.destination_station}\n"
            f"Coach: {_value(journey.coach_number)} · Seat: {_value(journey.seat_number)}\n"
            f"PNR: {journey.pnr}"
        )
    return "\n".join(parts)


def format_one_day_reminder(journey: JourneyRead) -> str:
    return (
        "🚆 Journey Reminder: Tomorrow\n\n"
        f"Train: {journey.train_name} ({journey.train_number})\n"
        f"Date: {_format_date(journey.journey_date)}\n"
        f"From: {journey.boarding_station}\n"
        f"To: {journey.destination_station}\n"
        f"Departure: {_format_time(journey.departure_time)}\n"
        f"Arrival: {_format_time(journey.arrival_time)}\n"
        f"Coach: {_value(journey.coach_number)}\n"
        f"Seat/Berth: {_value(journey.seat_number)}\n"
        f"PNR: {journey.pnr}"
    )


def format_two_hour_reminder(journey: JourneyRead) -> str:
    return (
        "⏰ Train departs in about 2 hours\n\n"
        f"Train: {journey.train_name} ({journey.train_number})\n"
        f"Departure: {_format_time(journey.departure_time)}\n"
        f"Boarding: {journey.boarding_station}\n"
        f"Coach: {_value(journey.coach_number)}\n"
        f"Seat: {_value(journey.seat_number)}"
    )


def format_thirty_minute_reminder(journey: JourneyRead) -> str:
    return (
        "🚨 Final Travel Reminder\n\n"
        f"Boarding Station: {journey.boarding_station}\n"
        f"Departure: {_format_time(journey.departure_time)}\n"
        f"Coach: {_value(journey.coach_number)}\n"
        f"Seat: {_value(journey.seat_number)}\n"
        f"Platform: {_value(journey.platform_number)}"
    )


def format_morning_summary(journeys: list[JourneyRead]) -> str:
    if not journeys:
        return "No journeys scheduled today."

    return format_journey_list("🚆 Today's Travel Plan", journeys)


def format_dashboard(data: dict, timezone_name: str) -> str:
    next_journey = data.get("next_journey")
    text = (
        "📊 Travel Dashboard\n\n"
        f"Active Journeys: {data['active_journeys']}\n\n"
        f"Today's Journeys: {data['today_journeys']}\n\n"
        f"Upcoming Journeys: {data['upcoming_journeys']}"
    )

    if next_journey:
        text += (
            "\n\nNext Journey:\n"
            f"{next_journey.train_name}\n"
            f"{_relative_date(next_journey.journey_date, timezone_name)} "
            f"{_format_time(next_journey.departure_time)}"
        )
    return text


def format_refresh_result(result: RefreshJourneyResult) -> str:
    if result.error:
        return f"Refresh failed for PNR {result.pnr}.\n\n{result.error}"

    if not result.changes:
        return (
            "✅ Journey refreshed\n\n"
            f"PNR: {result.pnr}\n"
            "No changes found."
        )

    changes = "\n".join(
        f"- {_field_label(change.field_name)}: {_value(change.old_value)} → {_value(change.new_value)}"
        for change in result.changes
    )
    return f"✅ Journey refreshed\n\nPNR: {result.pnr}\n\nChanges:\n{changes}"


def format_status_change(journey: JourneyRead, change: JourneyChange) -> str | None:
    field = change.field_name

    if field in {"booking_status", "passenger_status"}:
        return (
            "✅ Ticket Status Updated\n\n"
            f"PNR: {journey.pnr}\n\n"
            f"Status changed from {_value(change.old_value)} to {_value(change.new_value)}.\n\n"
            f"Coach: {_value(journey.coach_number)}\n"
            f"Seat: {_value(journey.seat_number)}"
        )

    if field == "coach_number":
        return (
            "🔄 Coach Updated\n\n"
            f"Old Coach: {_value(change.old_value)}\n"
            f"New Coach: {_value(change.new_value)}\n\n"
            f"Seat: {_value(journey.seat_number)}"
        )

    if field == "seat_number":
        return (
            "🔄 Seat Updated\n\n"
            f"PNR: {journey.pnr}\n"
            f"Old Seat: {_value(change.old_value)}\n"
            f"New Seat: {_value(change.new_value)}\n\n"
            f"Coach: {_value(journey.coach_number)}"
        )

    if field == "platform_number" and change.new_value:
        return (
            "🚉 Platform Available\n\n"
            f"Train: {journey.train_name} ({journey.train_number})\n"
            f"Platform: {_value(change.new_value)}\n"
            f"Departure: {_format_time(journey.departure_time)}"
        )

    if field == "is_cancelled" and change.new_value == "True":
        return (
            "🚫 Train Cancelled\n\n"
            f"PNR: {journey.pnr}\n"
            f"Train: {journey.train_name} ({journey.train_number})"
        )

    if field in {"journey_date", "departure_time", "arrival_time"}:
        return (
            "🕒 Schedule Updated\n\n"
            f"PNR: {journey.pnr}\n"
            f"{_field_label(field)} changed from {_value(change.old_value)} to {_value(change.new_value)}."
        )

    return None


def help_text() -> str:
    return (
        "RailAssist Commands\n\n"
        "/addpnr <pnr> - Add a new PNR\n"
        "/next - Show next journey\n"
        "/today - Show today's journeys\n"
        "/upcoming - Show next 5 upcoming journeys\n"
        "/week - Show journeys in the next 7 days\n"
        "/month - Show journeys in the next 30 days\n"
        "/pnr <pnr> - View a specific PNR\n"
        "/refresh <pnr> - Force a fresh lookup\n"
        "/delete <pnr> - Stop tracking a PNR\n"
        "/dashboard - Show travel dashboard\n"
        "/history - Show completed journeys\n"
        "/help - Show this help\n\n"
        "You can also send a 10-digit PNR directly."
    )


def _format_date(value: date) -> str:
    return value.strftime("%d-%b-%Y")


def _format_time(value) -> str:
    return value.strftime("%I:%M %p")


def _value(value) -> str:
    if value is None or value == "":
        return "TBD"
    return str(value)


def _relative_date(value: date, timezone_name: str) -> str:
    today = local_now(timezone_name).date()
    if value == today:
        return "Today"
    if (value - today).days == 1:
        return "Tomorrow"
    return _format_date(value)


def _field_label(field_name: str) -> str:
    labels = {
        "train_number": "Train Number",
        "train_name": "Train Name",
        "journey_date": "Journey Date",
        "boarding_station": "Boarding Station",
        "destination_station": "Destination Station",
        "departure_time": "Departure Time",
        "arrival_time": "Arrival Time",
        "coach_number": "Coach",
        "seat_number": "Seat",
        "travel_class": "Class",
        "passenger_status": "Passenger Status",
        "booking_status": "Current Status",
        "platform_number": "Platform",
        "delay_minutes": "Delay",
        "is_cancelled": "Cancellation Status",
    }
    return labels.get(field_name, field_name.replace("_", " ").title())
