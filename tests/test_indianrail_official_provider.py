from datetime import date, time

from app.config import Settings
from app.pnr.providers.indianrail_official import IndianRailOfficialProvider


def test_indianrail_official_provider_parses_common_response_shape() -> None:
    provider = IndianRailOfficialProvider(Settings(pnr_provider="indianrail_official"))

    details = provider._parse_payload(
        "1234567890",
        {
            "pnrNumber": "1234567890",
            "trainNumber": "12124",
            "trainName": "DECCAN QUEEN",
            "dateOfJourney": "25-Jul-2026",
            "sourceStation": "PUNE",
            "destinationStation": "DR",
            "reservationUpto": "DR",
            "boardingPoint": "PUNE",
            "journeyClass": "CC",
            "departureTime": "07:15",
            "arrivalTime": "10:35",
            "passengerList": [
                {
                    "passengerSerialNumber": 1,
                    "bookingStatusDetails": "CNF/C1/42",
                    "currentStatusDetails": "CNF/C1/42",
                    "currentCoachId": "C1",
                    "currentBerthNo": "42",
                }
            ],
        },
    )

    assert details.journey_date == date(2026, 7, 25)
    assert details.departure_time == time(7, 15)
    assert details.arrival_time == time(10, 35)
    assert details.coach_number == "C1"
    assert details.seat_number == "42"
    assert details.booking_status == "CNF/C1/42"
