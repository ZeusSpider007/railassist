from app.config import Settings
from app.exceptions import PNRProviderError
from app.pnr.providers.base import PNRProvider
from app.pnr.providers.http import HTTPPNRProvider
from app.pnr.providers.indianrailapi import IndianRailAPIProvider
from app.pnr.providers.indianrail_official import IndianRailOfficialProvider
from app.pnr.providers.mock import MockPNRProvider


def create_pnr_provider(settings: Settings) -> PNRProvider:
    if settings.pnr_provider == "mock":
        return MockPNRProvider(settings)
    if settings.pnr_provider == "http":
        return HTTPPNRProvider(settings)
    if settings.pnr_provider == "indianrailapi":
        return IndianRailAPIProvider(settings)
    if settings.pnr_provider == "indianrail_official":
        return IndianRailOfficialProvider(settings)
    raise PNRProviderError(f"Unsupported PNR provider: {settings.pnr_provider}")
