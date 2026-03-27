from __future__ import annotations

from datetime import date
from pathlib import Path

from app.parser import parse_ajax_results, parse_html_results

FIXTURE_DIR = Path(__file__).parent / "fixtures"


def test_parse_ajax_results_normalizes_fields():
    payload = (FIXTURE_DIR / "getresults_sample.json").read_text(encoding="utf-8")

    results = parse_ajax_results(
        park_id=8,
        check_in=date(2026, 3, 20),
        check_out=date(2026, 3, 22),
        payload=payload,
    )

    # Only 3 sites have GPS in park 8's bounding box; the 4th is in park 9
    assert len(results) == 3
    assert results[0].site_name == "Upper Loop 14"
    assert results[0].available is True
    assert results[0].site_type == "Camping - Tent/Non-Electric"
    assert results[1].is_ada is True
    assert results[1].site_type == "Yurt - 20 Ft."
    assert results[2].is_overnight is False  # Picnic


def test_parse_ajax_results_filters_by_park_gps():
    payload = (FIXTURE_DIR / "getresults_sample.json").read_text(encoding="utf-8")

    # Query for park 9 (Sanborn) — only the 4th site is in that GPS range
    results = parse_ajax_results(
        park_id=9,
        check_in=date(2026, 3, 20),
        check_out=date(2026, 3, 22),
        payload=payload,
    )

    assert len(results) == 1
    assert results[0].site_name == "Other Park Site"
    assert results[0].park_id == 9


def test_parse_ajax_results_booked_is_unavailable():
    payload = (FIXTURE_DIR / "getresults_sample.json").read_text(encoding="utf-8")

    results = parse_ajax_results(
        park_id=8,
        check_in=date(2026, 3, 20),
        check_out=date(2026, 3, 22),
        payload=payload,
    )

    assert results[2].available is False  # Picnic A has reason_code=Booked


def test_parse_html_results_extracts_table_rows():
    html = (FIXTURE_DIR / "index_camping_sample.html").read_text(encoding="utf-8")

    results = parse_html_results(
        park_id=6,
        park_name="Joseph D. Grant County Park",
        check_in=date(2026, 3, 20),
        check_out=date(2026, 3, 22),
        html=html,
    )

    assert len(results) == 4
    assert results[0].site_name == "Ridge 21"
    assert results[0].available is True
    assert results[1].is_ada is True
    assert results[2].is_overnight is False
    assert results[3].available is False
