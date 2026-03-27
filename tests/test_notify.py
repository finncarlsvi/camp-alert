from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest

from app.config import AppConfig
from app.notify import NotificationError, send_alert
from app.parser import CampsiteResult


def _config() -> AppConfig:
    return AppConfig.model_validate(
        {
            "polling": {
                "interval_minutes": 15,
                "booking_horizon_weeks": 20,
                "request_timeout_seconds": 20,
                "max_retries": 3,
            },
            "vpn": {"enabled": False, "proxy_url": None},
            "notifications": {
                "provider": "twilio_whatsapp",
                "to": "whatsapp:+15551234567",
            },
            "search": {
                "parks": [8],
                "exclude_ada": True,
                "overnight_only": True,
                "check_in_weekdays": ["friday"],
                "nights": 2,
                "include_horse": False,
            },
            "blackout_weekends": [],
        }
    )


def _campsite() -> CampsiteResult:
    return CampsiteResult(
        park_id=8,
        park_name="Mt. Madonna County Park",
        site_name="Upper Loop 14",
        site_type="Camping - Tent/Non-Electric",
        is_ada=False,
        is_overnight=True,
        available=True,
        check_in=date(2026, 3, 20),
        check_out=date(2026, 3, 22),
    )


def test_send_alert_calls_twilio(monkeypatch):
    called = {}

    class FakeMessages:
        def create(self, **kwargs):
            called.update(kwargs)
            return SimpleNamespace(sid="SM123")

    class FakeClient:
        def __init__(self, account_sid, auth_token):
            assert account_sid == "sid"
            assert auth_token == "token"
            self.messages = FakeMessages()

    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "sid")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "token")
    monkeypatch.setenv("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")
    monkeypatch.setattr("app.notify.Client", FakeClient)

    sid = send_alert(_config(), _campsite())

    assert sid == "SM123"
    assert called["to"] == "whatsapp:+15551234567"
    assert "Mt. Madonna County Park" in called["body"]
    assert "park_idno=8" in called["body"]


def test_send_alert_requires_env_vars(monkeypatch):
    monkeypatch.delenv("TWILIO_ACCOUNT_SID", raising=False)
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("TWILIO_WHATSAPP_FROM", raising=False)

    with pytest.raises(NotificationError):
        send_alert(_config(), _campsite())
