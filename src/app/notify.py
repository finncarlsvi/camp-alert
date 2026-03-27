from __future__ import annotations

import os
from collections import defaultdict
from datetime import date

from twilio.rest import Client

from app.config import AppConfig
from app.parser import CampsiteResult


class NotificationError(RuntimeError):
    pass


def _get_client() -> tuple[Client, str]:
    account_sid = os.getenv("TWILIO_ACCOUNT_SID")
    auth_token = os.getenv("TWILIO_AUTH_TOKEN")
    from_whatsapp = os.getenv("TWILIO_WHATSAPP_FROM")

    if not account_sid or not auth_token or not from_whatsapp:
        raise NotificationError(
            "Missing Twilio environment variables: TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_WHATSAPP_FROM"
        )

    return Client(account_sid, auth_token), from_whatsapp


def send_alert(config: AppConfig, campsite: CampsiteResult) -> str:
    client, from_whatsapp = _get_client()
    body = (
        "Campsite available!\n"
        f"Park: {campsite.park_name}\n"
        f"Site: {campsite.site_name}\n"
        f"Dates: {campsite.check_in} to {campsite.check_out}\n"
        f"Book: https://gooutsideandplay.org/Index.asp?actiontype=camping&park_idno={campsite.park_id}"
    )
    message = client.messages.create(
        from_=from_whatsapp,
        to=config.notifications.to,
        body=body,
    )
    return str(message.sid)


def send_change_notification(
    config: AppConfig,
    added: list[CampsiteResult],
    removed: list[CampsiteResult],
) -> str:
    """Send a message when availability changes (new spots or spots gone)."""
    client, from_whatsapp = _get_client()

    lines: list[str] = ["Uvas Canyon camping update:\n"]

    if added:
        lines.append("NEW spots:")
        for s in added:
            lines.append(f"  + Site {s.site_name} ({s.check_in} - {s.check_out})")

    if removed:
        lines.append("GONE:")
        for s in removed:
            lines.append(f"  - Site {s.site_name} ({s.check_in} - {s.check_out})")

    lines.append(f"\nBook: https://gooutsideandplay.org/Index.asp?actiontype=camping&park_idno=12")

    message = client.messages.create(
        from_=from_whatsapp,
        to=config.notifications.to,
        body="\n".join(lines),
    )
    return str(message.sid)


def send_daily_digest(
    config: AppConfig,
    available: list[CampsiteResult],
) -> str:
    """Send a daily summary of all Fridays with available tent sites."""
    client, from_whatsapp = _get_client()

    if not available:
        body = "Uvas Canyon daily update:\n\nNo Fri-Sun tent sites available in the next 20 weeks."
    else:
        # Group by weekend
        by_weekend: dict[date, list[str]] = defaultdict(list)
        for s in available:
            by_weekend[s.check_in].append(s.site_name)

        lines = ["Uvas Canyon daily update:\n"]
        for friday in sorted(by_weekend):
            sites = by_weekend[friday]
            lines.append(f"{friday.strftime('%b %d')} (Fri-Sun): {len(sites)} sites — {', '.join(sites)}")

        lines.append(f"\nBook: https://gooutsideandplay.org/Index.asp?actiontype=camping&park_idno=12")
        body = "\n".join(lines)

    message = client.messages.create(
        from_=from_whatsapp,
        to=config.notifications.to,
        body=body,
    )
    return str(message.sid)
