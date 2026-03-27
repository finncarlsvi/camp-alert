from __future__ import annotations

from app.config import SearchConfig
from app.parser import CampsiteResult

# Type name patterns from the real API (e.g. "Camping - Tent/Non-Electric",
# "Camping - RV/Electric", "Camping - Hike-In", "Yurt - 20 Ft.")
CAMPING_KEYWORDS = ("camping", "yurt", "tent", "rv", "hike")
EXCLUDED_KEYWORDS = ("camp host", "group camping", "boat", "picnic", "special facility")


def filter_results(results: list[CampsiteResult], search: SearchConfig) -> list[CampsiteResult]:
    filtered: list[CampsiteResult] = []
    for item in results:
        if not item.available:
            continue
        if item.park_id not in search.parks:
            continue
        if search.exclude_ada and item.is_ada:
            continue
        if search.overnight_only and not item.is_overnight:
            continue
        if search.exclude_rv and "rv" in item.site_type.lower():
            continue
        if not _is_allowed_type(item.site_type, item.site_name, include_horse=search.include_horse):
            continue
        filtered.append(item)
    return filtered


def _is_allowed_type(site_type: str, site_name: str = "", *, include_horse: bool) -> bool:
    normalized = site_type.lower()
    name_lower = site_name.lower()
    if any(kw in normalized for kw in EXCLUDED_KEYWORDS):
        return False
    # Horse camps are sometimes typed as "Camping - Tent/Non-Electric"
    # but named "Horse Camp Only" — check both type and name
    is_horse = "horse" in normalized or "horse" in name_lower
    if is_horse:
        return include_horse
    return any(kw in normalized for kw in CAMPING_KEYWORDS)
