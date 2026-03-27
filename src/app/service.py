from __future__ import annotations

import json
import logging
import signal
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
from dotenv import load_dotenv
from tenacity import Retrying, stop_after_attempt, wait_exponential

from app.client import ReservationClient
from app.config import AppConfig, load_config
from app.filtering import filter_results
from app.notify import send_change_notification, send_daily_digest
from app.parser import CampsiteResult, parse_ajax_results, parse_html_results
from app.vpn import create_client, verify_connectivity
from app.weekends import generate_weekends


def _availability_key(c: CampsiteResult) -> str:
    return f"{c.park_id}|{c.site_name.strip().lower()}|{c.check_in.isoformat()}|{c.check_out.isoformat()}"


class PollingService:
    def __init__(self, config: AppConfig):
        self.config = config
        self._stop_requested = False
        self.logger = _build_logger()
        self._prev_available: dict[str, CampsiteResult] = {}
        self._last_digest: datetime | None = None

    def request_stop(self) -> None:
        self._stop_requested = True

    def run_forever(self, *, max_cycles: int | None = None) -> None:
        self._install_signal_handlers()

        with create_client(self.config) as http_client:
            if self.config.vpn.enabled and not verify_connectivity(http_client):
                self._log("vpn_connectivity_failed")

            reservation_client = ReservationClient(http_client)
            cycles = 0
            while not self._stop_requested:
                self.run_cycle(reservation_client)
                cycles += 1
                if max_cycles is not None and cycles >= max_cycles:
                    break
                self._sleep_until_next_cycle()

    def run_cycle(
        self,
        reservation_client: ReservationClient,
        *,
        start_date: date | None = None,
    ) -> None:
        today = start_date or date.today()
        weekends = generate_weekends(
            start_date=today,
            booking_horizon_weeks=self.config.polling.booking_horizon_weeks,
            check_in_weekdays=self.config.search.check_in_weekdays,
            nights=self.config.search.nights,
            blackouts=self.config.blackout_weekends,
        )

        self._log("poll_cycle_started", weekend_count=len(weekends), parks=len(self.config.search.parks))

        current_available: dict[str, CampsiteResult] = {}

        for weekend in weekends:
            if self._stop_requested:
                break
            payload = self._fetch_payload_with_retry(
                reservation_client=reservation_client,
                check_in=weekend.check_in,
                check_out=weekend.check_out,
                nights=weekend.nights,
            )
            if payload is None:
                continue

            for park_id in self.config.search.parks:
                results = self._parse_for_park(
                    park_id=park_id,
                    check_in=weekend.check_in,
                    check_out=weekend.check_out,
                    payload=payload,
                )
                filtered = filter_results(results, self.config.search)
                for c in filtered:
                    current_available[_availability_key(c)] = c

        # Detect changes
        prev_keys = set(self._prev_available)
        curr_keys = set(current_available)
        added_keys = curr_keys - prev_keys
        removed_keys = prev_keys - curr_keys

        if added_keys or removed_keys:
            added = [current_available[k] for k in sorted(added_keys)]
            removed = [self._prev_available[k] for k in sorted(removed_keys)]
            self._send_change(added, removed)

        self._prev_available = current_available

        # Daily digest
        self._maybe_send_digest(list(current_available.values()))

        self._log("poll_cycle_finished", available=len(current_available))

    def _send_change(self, added: list[CampsiteResult], removed: list[CampsiteResult]) -> None:
        try:
            sid = send_change_notification(self.config, added, removed)
            self._log(
                "change_alert_sent",
                added=len(added),
                removed=len(removed),
                message_sid=sid,
            )
        except Exception as exc:
            self._log("change_alert_failed", error=str(exc))

    def _maybe_send_digest(self, available: list[CampsiteResult]) -> None:
        now = datetime.now(UTC)
        if self._last_digest is not None and now - self._last_digest < timedelta(hours=24):
            return
        try:
            sid = send_daily_digest(self.config, available)
            self._last_digest = now
            self._log("daily_digest_sent", available=len(available), message_sid=sid)
        except Exception as exc:
            self._log("daily_digest_failed", error=str(exc))

    def _sleep_until_next_cycle(self) -> None:
        sleep_seconds = self.config.polling.interval_minutes * 60
        for _ in range(sleep_seconds):
            if self._stop_requested:
                break
            time.sleep(1)

    def _fetch_payload_with_retry(
        self,
        *,
        reservation_client: ReservationClient,
        check_in: date,
        check_out: date,
        nights: int,
    ) -> str | None:
        retries = max(self.config.polling.max_retries, 1)
        for attempt in Retrying(
            wait=wait_exponential(multiplier=1, min=1, max=30),
            stop=stop_after_attempt(retries),
            reraise=True,
        ):
            with attempt:
                try:
                    return reservation_client.fetch_ajax(
                        park_id=self.config.search.parks[0],
                        check_in=check_in,
                        check_out=check_out,
                    )
                except (httpx.HTTPError, ValueError) as exc:
                    self._log("ajax_fetch_failed", error=str(exc))
                    try:
                        html = reservation_client.fetch_html_fallback(
                            park_id=self.config.search.parks[0],
                            check_in=check_in,
                            nights=nights,
                        )
                        return html
                    except httpx.HTTPError:
                        raise exc
        return None

    def _parse_for_park(
        self,
        *,
        park_id: int,
        check_in: date,
        check_out: date,
        payload: str,
    ) -> list[CampsiteResult]:
        try:
            return parse_ajax_results(
                park_id=park_id,
                check_in=check_in,
                check_out=check_out,
                payload=payload,
            )
        except (json.JSONDecodeError, ValueError):
            return parse_html_results(
                park_id=park_id,
                check_in=check_in,
                check_out=check_out,
                html=payload,
            )

    def _install_signal_handlers(self) -> None:
        def _handler(_signum, _frame):
            self._log("shutdown_signal_received")
            self.request_stop()

        signal.signal(signal.SIGINT, _handler)
        signal.signal(signal.SIGTERM, _handler)

    def _log(self, event: str, **fields: object) -> None:
        payload = {"event": event, **fields}
        self.logger.info(json.dumps(payload, sort_keys=True))


def _build_logger() -> logging.Logger:
    logger = logging.getLogger("app.service")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.propagate = False
    return logger


def run(config_path: str | Path = "config/example.config.json") -> None:
    load_dotenv()
    config = load_config(config_path)
    service = PollingService(config)
    service.run_forever()
