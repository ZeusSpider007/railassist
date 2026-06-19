import pytest
from fastapi import HTTPException

from app.config import get_settings
from app.main import _ensure_cron_authorized


class DummyRequest:
    def __init__(self, authorization: str = "", secret: str | None = None) -> None:
        self.headers = {"Authorization": authorization} if authorization else {}
        self.query_params = {"secret": secret} if secret else {}


def test_cron_auth_accepts_bearer_secret(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "cron_secret", "secret-value")

    _ensure_cron_authorized(DummyRequest(authorization="Bearer secret-value"))


def test_cron_auth_rejects_missing_secret(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "cron_secret", "secret-value")

    with pytest.raises(HTTPException):
        _ensure_cron_authorized(DummyRequest())
