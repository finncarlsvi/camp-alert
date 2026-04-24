from __future__ import annotations

from collections import defaultdict
from datetime import date

import httpx

from app.config import AppConfig
from app.parser import CampsiteResult


class NotificationError(RuntimeError):
    pass


def _booking_url(park_id: int) -> str:
    return f"https://gooutsideandplay.org/Index.asp?actiontype=camping&park_idno={park_id}"


def _post(
    config: AppConfig,
    *,
    title: str,
    body: str,
    priority: int,
    click: str | None = None,
    tags: str | None = None,
) -> str:
    url = f"{config.notifications.server}/{config.notifications.topic}"
    headers = {
        "Title": title,
        "Priority": str(priority),
    }
    if tags:
        headers["Tags"] = tags
    if click:
        headers["Click"] = click

    try:
        response = httpx.post(
            url,
            content=body.encode("utf-8"),
            headers=headers,
            timeout=10.0,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise NotificationError(f"ntfy request failed: {exc}") from exc

    try:
        payload = response.json()
    except ValueError:
        return ""
    message_id = payload.get("id")
    return str(message_id) if message_id else ""


def send_alert(config: AppConfig, campsite: CampsiteResult) -> str:
    body = (
        f"Park: {campsite.park_name}\n"
        f"Site: {campsite.site_name}\n"
        f"Dates: {campsite.check_in} to {campsite.check_out}"
    )
    return _post(
        config,
        title="Campsite available!",
        body=body,
        priority=4,
        click=_booking_url(campsite.park_id),
        tags="tent",
    )


def send_change_notification(
    config: AppConfig,
    added: list[CampsiteResult],
    removed: list[CampsiteResult],
) -> str:
    """Send a message when availability changes (new spots or spots gone)."""
    lines: list[str] = []

    if added:
        lines.append("NEW spots:")
        for s in added:
            lines.append(f"  + Site {s.site_name} ({s.check_in} - {s.check_out})")

    if removed:
        lines.append("GONE:")
        for s in removed:
            lines.append(f"  - Site {s.site_name} ({s.check_in} - {s.check_out})")

    body = "\n".join(lines) if lines else "No changes."

    return _post(
        config,
        title="Uvas Canyon update",
        body=body,
        priority=4,
        click=_booking_url(12),
        tags="tent",
    )


def send_daily_digest(
    config: AppConfig,
    available: list[CampsiteResult],
) -> str:
    """Send a daily summary of all Fridays with available tent sites."""
    if not available:
        body = "No Fri-Sun tent sites available in the next 20 weeks."
    else:
        by_weekend: dict[date, list[str]] = defaultdict(list)
        for s in available:
            by_weekend[s.check_in].append(s.site_name)

        lines: list[str] = []
        for friday in sorted(by_weekend):
            sites = by_weekend[friday]
            lines.append(
                f"{friday.strftime('%b %d')} (Fri-Sun): {len(sites)} sites — {', '.join(sites)}"
            )
        body = "\n".join(lines)

    return _post(
        config,
        title="Uvas Canyon daily",
        body=body,
        priority=2,
        click=_booking_url(12),
        tags="tent",
    )
