class RailAssistError(Exception):
    """Base application exception."""


class InvalidPNRError(RailAssistError):
    """Raised when a PNR does not match the Indian Railways 10-digit format."""


class JourneyNotFoundError(RailAssistError):
    """Raised when a requested journey is not available in the database."""


class PNRProviderError(RailAssistError):
    """Raised when the upstream PNR provider fails or returns unusable data."""


class PNRNotFoundError(PNRProviderError):
    """Raised when the upstream provider cannot find the PNR."""
