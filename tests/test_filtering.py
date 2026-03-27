from __future__ import annotations

from datetime import date

from app.config import SearchConfig
from app.filtering import filter_results
from app.parser import CampsiteResult


def _site(
    *,
    park_id: int = 8,
    name: str = "Upper Loop 14",
    site_type: str = "Camping - Tent/Non-Electric",
    overnight: bool = True,
    ada: bool = False,
    available: bool = True,
) -> CampsiteResult:
    return CampsiteResult(
        park_id=park_id,
        park_name="Mt. Madonna",
        site_name=name,
        site_type=site_type,
        is_ada=ada,
        is_overnight=overnight,
        available=available,
        check_in=date(2026, 3, 20),
        check_out=date(2026, 3, 22),
    )


def test_filter_results_enforces_ada_overnight_and_type():
    config = SearchConfig(
        parks=[8],
        exclude_ada=True,
        overnight_only=True,
        check_in_weekdays=["friday"],
        nights=2,
        include_horse=False,
    )
    items = [
        _site(),
        _site(name="ADA 7", ada=True),
        _site(name="Picnic A", site_type="Picnic - Covered A2", overnight=False),
        _site(name="Horse 1", site_type="Horse Camp"),
        _site(name="Wrong Park", park_id=3),
    ]

    filtered = filter_results(items, config)

    assert [x.site_name for x in filtered] == ["Upper Loop 14"]


def test_filter_results_allows_horse_when_configured():
    config = SearchConfig(
        parks=[8],
        exclude_ada=True,
        overnight_only=True,
        check_in_weekdays=["friday"],
        nights=2,
        include_horse=True,
    )
    items = [_site(name="Horse 1", site_type="Horse Camp")]

    filtered = filter_results(items, config)

    assert [x.site_name for x in filtered] == ["Horse 1"]


def test_filter_excludes_group_camping():
    config = SearchConfig(
        parks=[8],
        exclude_ada=True,
        overnight_only=True,
        check_in_weekdays=["friday"],
        nights=2,
        include_horse=False,
    )
    items = [_site(name="Group A", site_type="Group Camping - 50 People")]

    filtered = filter_results(items, config)

    assert filtered == []
