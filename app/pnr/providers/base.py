from typing import Protocol

from app.schemas import PNRDetails


class PNRProvider(Protocol):
    async def fetch(self, pnr: str) -> PNRDetails:
        """Fetch current PNR details from an upstream source."""
