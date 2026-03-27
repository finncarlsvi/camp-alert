from __future__ import annotations

import httpx
import respx

from app.config import AppConfig
from app.vpn import create_client, verify_connectivity


def _config() -> AppConfig:
    return AppConfig.model_validate(
        {
            "polling": {
                "interval_minutes": 15,
                "booking_horizon_weeks": 20,
                "request_timeout_seconds": 20,
                "max_retries": 3,
            },
            "vpn": {"enabled": True, "proxy_url": "socks5h://config:1080"},
            "notifications": {
                "provider": "twilio_whatsapp",
                "to": "whatsapp:+15551234567",
            },
            "search": {
                "parks": [3, 6, 8, 9, 12],
                "exclude_ada": True,
                "overnight_only": True,
                "check_in_weekdays": ["friday"],
                "nights": 2,
                "include_horse": False,
            },
            "blackout_weekends": [],
        }
    )


def test_create_client_uses_timeout_and_user_agent(monkeypatch):
    monkeypatch.setenv("NORDVPN_PROXY_URL", "socks5h://env:1080")
    client = create_client(_config())
    try:
        assert client.timeout.connect == 20
        assert "Mozilla/5.0" in client.headers["User-Agent"]
    finally:
        client.close()


@respx.mock
def test_verify_connectivity_success_and_failure():
    respx.get("https://api.ipify.org?format=json").mock(
        return_value=httpx.Response(200, json={"ip": "1.2.3.4"})
    )
    with httpx.Client() as client:
        assert verify_connectivity(client) is True

    with httpx.Client(transport=httpx.MockTransport(lambda _: (_ for _ in ()).throw(httpx.ConnectError("boom")))) as failing:
        assert verify_connectivity(failing) is False
