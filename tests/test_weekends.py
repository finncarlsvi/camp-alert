from __future__ import annotations

from datetime import date

from app.config import BlackoutWeekend
from app.weekends import format_api_date, generate_weekends


def test_generate_friday_weekends_from_non_friday_start():
    weekends = generate_weekends(
        start_date=date(2026, 3, 16),  # Monday
        booking_horizon_weeks=3,
        check_in_weekdays=["friday"],
        nights=2,
    )

    assert [w.check_in for w in weekends] == [
        date(2026, 3, 20),
        date(2026, 3, 27),
        date(2026, 4, 3),
    ]
    assert weekends[0].check_out == date(2026, 3, 22)


def test_generate_weekends_excludes_blackout_overlap():
    weekends = generate_weekends(
        start_date=date(2026, 3, 16),
        booking_horizon_weeks=4,
        check_in_weekdays=["friday"],
        nights=2,
        blackouts=[
            BlackoutWeekend(start=date(2026, 3, 27), reason="skip one"),
            BlackoutWeekend(start=date(2026, 4, 3), end=date(2026, 4, 5), reason="range"),
        ],
    )

    assert [w.check_in for w in weekends] == [
        date(2026, 3, 20),
        date(2026, 4, 10),
    ]


def test_generate_multiple_weekdays():
    weekends = generate_weekends(
        start_date=date(2026, 3, 16),  # Monday
        booking_horizon_weeks=2,
        check_in_weekdays=["friday", "saturday"],
        nights=1,
    )

    assert [w.check_in for w in weekends] == [
        date(2026, 3, 20),  # Friday
        date(2026, 3, 21),  # Saturday
        date(2026, 3, 27),  # Friday
        date(2026, 3, 28),  # Saturday
    ]
    assert weekends[0].check_out == date(2026, 3, 21)


def test_format_api_date_matches_expected_pattern():
    assert format_api_date(date(2026, 3, 5)) == "3/5/2026"
