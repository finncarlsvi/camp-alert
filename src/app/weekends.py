from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterable

from app.config import BlackoutWeekend

WEEKDAY_TO_INT = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}


@dataclass(frozen=True)
class Weekend:
    check_in: date
    check_out: date
    nights: int


def format_api_date(value: date) -> str:
    return f"{value.month}/{value.day}/{value.year}"


def generate_weekends(
    *,
    start_date: date,
    booking_horizon_weeks: int,
    check_in_weekdays: list[str],
    nights: int,
    blackouts: Iterable[BlackoutWeekend] = (),
) -> list[Weekend]:
    blackout_ranges = [
        (b.start, b.end or b.start + timedelta(days=nights))
        for b in blackouts
    ]

    weekends: list[Weekend] = []
    for weekday_name in check_in_weekdays:
        target_weekday = WEEKDAY_TO_INT[weekday_name.lower()]
        first_check_in = _next_weekday_on_or_after(start_date, target_weekday)

        for week in range(booking_horizon_weeks):
            check_in = first_check_in + timedelta(days=7 * week)
            check_out = check_in + timedelta(days=nights)
            weekend = Weekend(check_in=check_in, check_out=check_out, nights=nights)
            if _overlaps_blackout(weekend, blackout_ranges):
                continue
            weekends.append(weekend)

    weekends.sort(key=lambda w: w.check_in)
    return weekends


def _next_weekday_on_or_after(start: date, target_weekday: int) -> date:
    offset = (target_weekday - start.weekday()) % 7
    return start + timedelta(days=offset)


def _overlaps_blackout(
    weekend: Weekend,
    blackout_ranges: list[tuple[date, date]],
) -> bool:
    for blackout_start, blackout_end in blackout_ranges:
        if weekend.check_in <= blackout_end and weekend.check_out >= blackout_start:
            return True
    return False
