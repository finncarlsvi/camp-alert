from __future__ import annotations

from datetime import date

from app.parser import CampsiteResult
from app.state import StateStore


def _site() -> CampsiteResult:
    return CampsiteResult(
        park_id=8,
        park_name="Mt. Madonna",
        site_name="Upper Loop 14",
        site_type="Camping - Tent/Non-Electric",
        is_ada=False,
        is_overnight=True,
        available=True,
        check_in=date(2026, 3, 20),
        check_out=date(2026, 3, 22),
    )


def test_state_store_deduplicates_alerts(tmp_path):
    store = StateStore(tmp_path / "state.db")
    try:
        campsite = _site()

        first = store.sync_available([campsite])
        assert len(first) == 1
        assert store.get_status(campsite) == "new"

        store.mark_alerted(campsite)
        assert store.get_status(campsite) == "alerted"

        second = store.sync_available([campsite])
        assert second == []
        assert store.get_status(campsite) == "alerted"
    finally:
        store.close()


def test_state_store_resets_to_new_when_site_reappears(tmp_path):
    store = StateStore(tmp_path / "state.db")
    try:
        campsite = _site()
        store.sync_available([campsite])
        store.mark_alerted(campsite)

        store.sync_available([])
        assert store.get_status(campsite) == "gone"

        reappeared = store.sync_available([campsite])
        assert len(reappeared) == 1
        assert store.get_status(campsite) == "new"
    finally:
        store.close()
