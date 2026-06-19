import asyncio
from datetime import date, time

from app.config import Settings
from app.pnr.providers.indianrailapi import IndianRailAPIProvider


def test_indianrailapi_provider_parses_pnr_and_schedule(monkeypatch) -> None:
    async def run_test() -> None:
        provider = IndianRailAPIProvider(
            Settings(pnr_provider="indianrailapi", indianrailapi_key="test-key")
        )

        async def fake_schedule(train_number: str):
            assert train_number == "13164"
            return {
                "Status": "SUCCESS",
                "ResponseCode": "200",
                "Route": [
                    {
                        "StationCode": "NILE",
                        "StationName": "NIMITITA",
                        "ArrivalTime": "08:00:00",
                        "DepartureTime": "08:05:00",
                    },
                    {
                        "StationCode": "SDAH",
                        "StationName": "SEALDAH",
                        "ArrivalTime": "12:30:00",
                        "DepartureTime": "12:30:00",
                    },
                ],
            }

        monkeypatch.setattr(provider, "_get_schedule_payload", fake_schedule)

        details = await provider._parse_pnr_payload(
            "6719687062",
            {
                "PnrNumber": "6719687062",
                "Status": "SUCCESS",
                "ResponseCode": "200",
                "TrainNumber": "13164",
                "TrainName": "HATE BAZARE EXP",
                "JourneyClass": "SL",
                "From": "NIMITITA [NILE]",
                "To": "SEALDAH [SDAH]",
                "JourneyDate": "23-09-2026",
                "Passangers": [
                    {
                        "Passenger": "Passenger 1",
                        "BookingStatus": "RLWL/-/16/GN",
                        "CurrentStatus": "CNF/S6/71/GN",
                    }
                ],
            },
        )

        assert details.journey_date == date(2026, 9, 23)
        assert details.departure_time == time(8, 5)
        assert details.arrival_time == time(12, 30)
        assert details.coach_number == "S6"
        assert details.seat_number == "71"
        assert details.booking_status == "CNF/S6/71/GN"

    asyncio.run(run_test())
