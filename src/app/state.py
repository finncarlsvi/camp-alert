from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from app.parser import CampsiteResult


class StateStore:
    def __init__(self, db_path: str | Path):
        self._db_path = str(db_path)
        self._conn = sqlite3.connect(self._db_path)
        self._conn.row_factory = sqlite3.Row
        self._initialize()

    def _initialize(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS availability_state (
                dedup_key TEXT PRIMARY KEY,
                park_id INTEGER NOT NULL,
                site_name TEXT NOT NULL,
                check_in TEXT NOT NULL,
                check_out TEXT NOT NULL,
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                alerted_at TEXT,
                status TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def sync_available(
        self,
        campsites: list[CampsiteResult],
        *,
        observed_at: datetime | None = None,
    ) -> list[CampsiteResult]:
        now = observed_at or datetime.now(UTC)
        now_iso = now.isoformat()
        seen_keys = {dedup_key(c) for c in campsites}

        self._mark_gone(seen_keys=seen_keys, now_iso=now_iso)

        to_alert: list[CampsiteResult] = []
        for campsite in campsites:
            key = dedup_key(campsite)
            row = self._conn.execute(
                "SELECT status, alerted_at FROM availability_state WHERE dedup_key = ?",
                (key,),
            ).fetchone()

            if row is None:
                self._conn.execute(
                    """
                    INSERT INTO availability_state (
                        dedup_key, park_id, site_name, check_in, check_out,
                        first_seen_at, last_seen_at, alerted_at, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        key,
                        campsite.park_id,
                        campsite.site_name,
                        campsite.check_in.isoformat(),
                        campsite.check_out.isoformat(),
                        now_iso,
                        now_iso,
                        None,
                        "new",
                    ),
                )
                to_alert.append(campsite)
                continue

            if row["status"] == "gone":
                self._conn.execute(
                    """
                    UPDATE availability_state
                    SET status = 'new', first_seen_at = ?, last_seen_at = ?, alerted_at = NULL
                    WHERE dedup_key = ?
                    """,
                    (now_iso, now_iso, key),
                )
                to_alert.append(campsite)
                continue

            self._conn.execute(
                "UPDATE availability_state SET last_seen_at = ? WHERE dedup_key = ?",
                (now_iso, key),
            )
            if row["status"] == "new" and row["alerted_at"] is None:
                to_alert.append(campsite)

        self._conn.commit()
        return to_alert

    def mark_alerted(self, campsite: CampsiteResult, *, alerted_at: datetime | None = None) -> None:
        at = alerted_at or datetime.now(UTC)
        key = dedup_key(campsite)
        self._conn.execute(
            """
            UPDATE availability_state
            SET status = 'alerted', alerted_at = ?, last_seen_at = ?
            WHERE dedup_key = ?
            """,
            (at.isoformat(), at.isoformat(), key),
        )
        self._conn.commit()

    def get_status(self, campsite: CampsiteResult) -> str | None:
        key = dedup_key(campsite)
        row = self._conn.execute(
            "SELECT status FROM availability_state WHERE dedup_key = ?",
            (key,),
        ).fetchone()
        if row is None:
            return None
        return str(row["status"])

    def _mark_gone(self, *, seen_keys: set[str], now_iso: str) -> None:
        active_rows = self._conn.execute(
            "SELECT dedup_key FROM availability_state WHERE status IN ('new', 'alerted')"
        ).fetchall()
        for row in active_rows:
            key = str(row["dedup_key"])
            if key in seen_keys:
                continue
            self._conn.execute(
                "UPDATE availability_state SET status = 'gone', last_seen_at = ? WHERE dedup_key = ?",
                (now_iso, key),
            )


def dedup_key(campsite: CampsiteResult) -> str:
    return (
        f"{campsite.park_id}|{campsite.site_name.strip().lower()}|"
        f"{campsite.check_in.isoformat()}|{campsite.check_out.isoformat()}"
    )
