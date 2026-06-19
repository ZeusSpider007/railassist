import asyncio
from datetime import date, time, timedelta

from app.config import Settings
from app.exceptions import PNRNotFoundError
from app.schemas import PNRDetails
from app.time_utils import local_now


class MockPNRProvider:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def fetch(self, pnr: str) -> PNRDetails:
        await asyncio.sleep(0)

        if pnr == "0000000000":
            raise PNRNotFoundError("PNR was not found by the mock provider.")

        offset_days = 1 + (int(pnr[-2:]) % 14)
        journey_date = local_now(self.settings.scheduler_timezone).date() + timedelta(days=offset_days)
        route = int(pnr[-1]) % 2

        if route == 0:
            train_number = "12124"
            train_name = "Deccan Queen"
            boarding_station = "Pune Junction"
            destination_station = "Dadar"
            departure_time = time(7, 15)
            arrival_time = time(10, 35)
        else:
            train_number = "12127"
            train_name = "Intercity Express"
            boarding_station = "Dadar"
            destination_station = "Pune Junction"
            departure_time = time(18, 30)
            arrival_time = time(22, 5)

        coach_number = f"C{(int(pnr[-3]) % 4) + 1}"
        seat_number = str((int(pnr[-4:-1]) % 72) + 1)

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
            travel_class="CC",
            passenger_status="CNF",
            booking_status="CNF",
            platform_number=None,
            delay_minutes=0,
            is_cancelled=False,
            raw_payload={"provider": "mock"},
        )
