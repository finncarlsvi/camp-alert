from __future__ import annotations

import json

import pytest

from app.config import ConfigLoadError, load_config


def test_load_config_success(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "polling": {
                    "interval_minutes": 15,
                    "booking_horizon_weeks": 20,
                    "request_timeout_seconds": 20,
                    "max_retries": 3,
                },
                "vpn": {"enabled": True, "proxy_url": "socks5h://u:p@h:1080"},
                "notifications": {
                    "provider": "twilio_whatsapp",
                    "to": "whatsapp:+15551234567",
                },
                "search": {
                    "parks": [3, 6, 8],
                    "exclude_ada": True,
                    "overnight_only": True,
                    "check_in_weekdays": ["friday"],
                    "nights": 2,
                },
                "blackout_weekends": [{"start": "2026-07-03", "reason": "Family"}],
            }
        ),
        encoding="utf-8",
    )

    cfg = load_config(path)

    assert cfg.search.parks == [3, 6, 8]
    assert cfg.search.nights == 2


def test_load_config_invalid_parks(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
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
                    "parks": [999],
                    "exclude_ada": True,
                    "overnight_only": True,
                    "check_in_weekdays": ["friday"],
                    "nights": 2,
                },
                "blackout_weekends": [],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ConfigLoadError) as exc:
        load_config(path)

    assert "unsupported park IDs" in str(exc.value)


def test_load_config_invalid_notification_to(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "polling": {
                    "interval_minutes": 15,
                    "booking_horizon_weeks": 20,
                    "request_timeout_seconds": 20,
                    "max_retries": 3,
                },
                "vpn": {"enabled": False, "proxy_url": None},
                "notifications": {"provider": "twilio_whatsapp", "to": "+15551234567"},
                "search": {
                    "parks": [3],
                    "exclude_ada": True,
                    "overnight_only": True,
                    "check_in_weekdays": ["friday"],
                    "nights": 2,
                },
                "blackout_weekends": [],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ConfigLoadError) as exc:
        load_config(path)

    assert "notifications.to" in str(exc.value)


def test_proxy_url_prefers_env_override(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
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
                    "parks": [3],
                    "exclude_ada": True,
                    "overnight_only": True,
                    "check_in_weekdays": ["friday"],
                    "nights": 2,
                },
                "blackout_weekends": [],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("NORDVPN_PROXY_URL", "socks5h://env:1080")

    cfg = load_config(path)

    assert cfg.resolved_proxy_url() == "socks5h://env:1080"
