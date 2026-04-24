from __future__ import annotations

from datetime import date

import httpx
import pytest
import respx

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
                "provider": "ntfy",
                "topic": "test-topic",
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


@respx.mock
def test_send_alert_posts_to_ntfy():
    route = respx.post("https://ntfy.sh/test-topic").mock(
        return_value=httpx.Response(
            200,
            json={"id": "abc123", "time": 0, "event": "message", "topic": "test-topic"},
        )
    )

    message_id = send_alert(_config(), _campsite())

    assert message_id == "abc123"
    assert route.called
    request = route.calls.last.request
    assert request.headers["Title"] == "Campsite available!"
    assert request.headers["Priority"] == "4"
    assert request.headers["Tags"] == "tent"
    assert request.headers["Click"] == (
        "https://gooutsideandplay.org/Index.asp?actiontype=camping&park_idno=8"
    )
    assert b"Mt. Madonna County Park" in request.content
    assert b"Upper Loop 14" in request.content


@respx.mock
def test_send_alert_uses_custom_server():
    config = _config()
    config.notifications.server = "https://ntfy.example.com"
    respx.post("https://ntfy.example.com/test-topic").mock(
        return_value=httpx.Response(200, json={"id": "x"})
    )

    assert send_alert(config, _campsite()) == "x"


@respx.mock
def test_send_alert_raises_on_http_error():
    respx.post("https://ntfy.sh/test-topic").mock(return_value=httpx.Response(500))

    with pytest.raises(NotificationError):
        send_alert(_config(), _campsite())


@respx.mock
def test_send_alert_raises_on_network_error():
    respx.post("https://ntfy.sh/test-topic").mock(side_effect=httpx.ConnectError("boom"))

    with pytest.raises(NotificationError):
        send_alert(_config(), _campsite())
