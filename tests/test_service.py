from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx

from app.config import AppConfig
from app.service import PollingService

FIXTURE_DIR = Path(__file__).parent / "fixtures"


class FakeReservationClient:
    def __init__(self, ajax_payload: str):
        self._ajax_payload = ajax_payload

    def fetch_ajax(self, *, park_id: int, check_in: date, check_out: date) -> str:
        return self._ajax_payload

    def fetch_html_fallback(self, *, park_id: int, check_in: date, nights: int) -> str:
        return ""


class FallbackReservationClient:
    def __init__(self, html_payload: str):
        self._html_payload = html_payload

    def fetch_ajax(self, *, park_id: int, check_in: date, check_out: date) -> str:
        raise httpx.ConnectError("no ajax")

    def fetch_html_fallback(self, *, park_id: int, check_in: date, nights: int) -> str:
        return self._html_payload


def _config() -> AppConfig:
    return AppConfig.model_validate(
        {
            "polling": {
                "interval_minutes": 15,
                "booking_horizon_weeks": 1,
                "request_timeout_seconds": 20,
                "max_retries": 2,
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


def test_run_cycle_sends_change_on_first_cycle(monkeypatch):
    payload = (FIXTURE_DIR / "getresults_sample.json").read_text(encoding="utf-8")
    service = PollingService(_config())
    client = FakeReservationClient(payload)

    change_calls: list[tuple[int, int]] = []
    digest_calls: list[int] = []

    def _fake_change(config, added, removed):
        change_calls.append((len(added), len(removed)))
        return "SM1"

    def _fake_digest(config, available):
        digest_calls.append(len(available))
        return "SM2"

    monkeypatch.setattr("app.service.send_change_notification", _fake_change)
    monkeypatch.setattr("app.service.send_daily_digest", _fake_digest)

    service.run_cycle(client, start_date=date(2026, 3, 20))

    # First cycle: Upper Loop 14 is the only site passing filters → 1 added
    assert change_calls == [(1, 0)]
    # Daily digest sent on first cycle
    assert digest_calls == [1]


def test_run_cycle_no_change_on_second_identical_cycle(monkeypatch):
    payload = (FIXTURE_DIR / "getresults_sample.json").read_text(encoding="utf-8")
    service = PollingService(_config())
    client = FakeReservationClient(payload)

    change_calls: list[tuple[int, int]] = []

    def _fake_change(config, added, removed):
        change_calls.append((len(added), len(removed)))
        return "SM1"

    def _fake_digest(config, available):
        return "SM2"

    monkeypatch.setattr("app.service.send_change_notification", _fake_change)
    monkeypatch.setattr("app.service.send_daily_digest", _fake_digest)

    service.run_cycle(client, start_date=date(2026, 3, 20))
    service.run_cycle(client, start_date=date(2026, 3, 20))

    # Second cycle has no changes
    assert change_calls == [(1, 0)]


def test_run_cycle_falls_back_to_html(monkeypatch):
    html = (FIXTURE_DIR / "index_camping_sample.html").read_text(encoding="utf-8")
    service = PollingService(_config())
    client = FallbackReservationClient(html)

    change_calls: list[tuple[int, int]] = []

    def _fake_change(config, added, removed):
        change_calls.append((len(added), len(removed)))
        return "SM1"

    def _fake_digest(config, available):
        return "SM2"

    monkeypatch.setattr("app.service.send_change_notification", _fake_change)
    monkeypatch.setattr("app.service.send_daily_digest", _fake_digest)

    service.run_cycle(client, start_date=date(2026, 3, 20))

    # Ridge 21 is the only HTML site passing filters
    assert change_calls == [(1, 0)]
