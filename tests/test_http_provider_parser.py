from datetime import date, time

from app.config import Settings
from app.pnr.providers.http import HTTPPNRProvider


def test_http_provider_parser_prefers_ticket_status_over_provider_status() -> None:
    settings = Settings(
        pnr_provider="http",
        pnr_http_endpoint="https://example.test/pnr/{pnr}",
    )
    provider = HTTPPNRProvider(settings)

    details = provider._parse_payload(
        "1234567890",
        {
            "status": "success",
            "data": {
                "trainNumber": "12124",
                "trainName": "Deccan Queen",
                "journeyDate": "25-Jul-2026",
                "boardingStation": "Pune Junction",
                "destinationStation": "Dadar",
                "departureTime": "07:15",
                "arrivalTime": "10:35",
                "passengerList": [
                    {
                        "bookingStatus": "WL 4",
                        "currentStatus": "CNF",
                        "coach": "C1",
                        "berthNo": "42",
                    }
                ],
            },
        },
    )

    assert details.journey_date == date(2026, 7, 25)
    assert details.departure_time == time(7, 15)
    assert details.booking_status == "CNF"
    assert details.passenger_status == "WL 4"
    assert details.coach_number == "C1"
    assert details.seat_number == "42"
