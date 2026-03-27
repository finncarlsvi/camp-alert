from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date

from bs4 import BeautifulSoup

PARK_NAMES: dict[int, str] = {
    3: "Coyote Lake Harvey Bear Ranch",
    6: "Joseph D. Grant County Park",
    8: "Mt. Madonna County Park",
    9: "Sanborn County Park",
    12: "Uvas Canyon County Park",
}

# GPS bounding boxes for each park (lat_min, lat_max, lon_min, lon_max)
_PARK_GPS_BOUNDS: list[tuple[int, float, float, float, float]] = [
    (3,  37.05, 37.11, -121.56, -121.50),   # Coyote Lake
    (6,  37.30, 37.40, -121.75, -121.65),   # Grant
    (8,  36.95, 37.05, -121.80, -121.68),   # Mt. Madonna
    (9,  37.15, 37.25, -122.12, -122.03),   # Sanborn
    (12, 37.05, 37.15, -121.85, -121.75),   # Uvas Canyon
]


@dataclass(frozen=True)
class CampsiteResult:
    park_id: int
    park_name: str
    site_name: str
    site_type: str
    is_ada: bool
    is_overnight: bool
    available: bool
    check_in: date
    check_out: date


def parse_ajax_results(
    *,
    park_id: int,
    check_in: date,
    check_out: date,
    payload: str | bytes,
) -> list[CampsiteResult]:
    """Parse the AJAX response from gooutsideandplay.org.

    The API ignores parent_idno and returns ALL sites across all parks.
    We use GPS coordinates to filter sites to the requested park.
    """
    data = json.loads(payload)
    rows = data.get("jsonPadicons") or []
    if not isinstance(rows, list):
        return []

    park_name = PARK_NAMES.get(park_id, f"Park {park_id}")
    parsed: list[CampsiteResult] = []
    for row in rows:
        if not isinstance(row, dict):
            continue

        # Filter to requested park using GPS
        resolved_park = _resolve_park_from_gps(row.get("gps_lat", 0), row.get("gps_long", 0))
        if resolved_park != park_id:
            continue

        site_name = str(row.get("name") or "Unknown Site").strip()
        site_type = str(row.get("type_name") or "unknown").strip()
        reservable = str(row.get("reservable", "0"))
        reason_code = str(row.get("reason_code") or "").strip()
        disable_access = str(row.get("disable_access") or "").strip()

        available = reservable == "1" and reason_code == ""
        is_ada = disable_access.upper() == "Y" or _contains_ada(site_name)
        is_overnight = _is_overnight_type(site_type)

        parsed.append(
            CampsiteResult(
                park_id=park_id,
                park_name=park_name,
                site_name=site_name,
                site_type=site_type,
                is_ada=is_ada,
                is_overnight=is_overnight,
                available=available,
                check_in=check_in,
                check_out=check_out,
            )
        )

    return parsed


def parse_html_results(
    *,
    park_id: int,
    check_in: date,
    check_out: date,
    html: str,
    park_name: str | None = None,
) -> list[CampsiteResult]:
    soup = BeautifulSoup(html, "html.parser")
    container = soup.select_one("div#list_camping")
    if container is None:
        return []

    resolved_name = park_name or PARK_NAMES.get(park_id, f"Park {park_id}")
    parsed: list[CampsiteResult] = []
    for row in container.select("table tr"):
        cells = row.find_all("td")
        if len(cells) < 4:
            continue

        site_name = cells[0].get_text(" ", strip=True)
        site_type = cells[1].get_text(" ", strip=True)
        description = cells[2].get_text(" ", strip=True)
        status_text = cells[3].get_text(" ", strip=True)

        if not site_name or site_name.lower() == "site":
            continue

        parsed.append(
            CampsiteResult(
                park_id=park_id,
                park_name=resolved_name,
                site_name=site_name,
                site_type=site_type,
                is_ada=_contains_ada(f"{site_name} {description}"),
                is_overnight=_is_overnight_type(site_type),
                available=_is_available_from_text(status_text),
                check_in=check_in,
                check_out=check_out,
            )
        )

    return parsed


def _resolve_park_from_gps(lat: float, lon: float) -> int | None:
    if lat == 0 and lon == 0:
        return None
    for park_id, lat_min, lat_max, lon_min, lon_max in _PARK_GPS_BOUNDS:
        if lat_min < lat < lat_max and lon_min < lon < lon_max:
            return park_id
    return None


def _contains_ada(text: str) -> bool:
    return "ada" in text.lower()


def _is_overnight_type(site_type: str) -> bool:
    normalized = site_type.lower()
    if "picnic" in normalized:
        return False
    if "boat" in normalized:
        return False
    if "special facility" in normalized:
        return False
    if "camp host" in normalized:
        return False
    return True


def _is_available_from_text(value: str) -> bool:
    normalized = value.strip().lower()
    return normalized in {"available", "open", "yes", "true", "1"}
