import pytest

from app.exceptions import InvalidPNRError
from app.pnr.service import validate_pnr


def test_validate_pnr_accepts_exactly_ten_digits() -> None:
    assert validate_pnr("1234567890") == "1234567890"


@pytest.mark.parametrize("value", ["", "123", "123456789", "12345678901", "12345abcde"])
def test_validate_pnr_rejects_invalid_values(value: str) -> None:
    with pytest.raises(InvalidPNRError):
        validate_pnr(value)
