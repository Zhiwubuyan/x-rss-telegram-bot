from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Iterator

from .models import FeedSource


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


class Database:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS feed_sources (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    source_type TEXT NOT NULL,
                    handle TEXT,
                    feed_url TEXT,
                    candidate_urls_json TEXT NOT NULL DEFAULT '[]',
                    active_url TEXT,
                    route_params TEXT,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    last_checked_at TEXT,
                    last_success_at TEXT,
                    last_error TEXT
                );

                CREATE TABLE IF NOT EXISTS feed_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id INTEGER NOT NULL,
                    source_name TEXT NOT NULL,
                    external_id TEXT NOT NULL,
                    link TEXT NOT NULL,
                    dedupe_key TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    published_at TEXT,
                    first_seen_at TEXT NOT NULL,
                    sent_at TEXT,
                    send_status TEXT NOT NULL,
                    send_error TEXT,
                    FOREIGN KEY(source_id) REFERENCES feed_sources(id)
                );

                CREATE TABLE IF NOT EXISTS run_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_type TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    status TEXT NOT NULL,
                    message TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_feed_sources_enabled
                    ON feed_sources(enabled);
                CREATE INDEX IF NOT EXISTS idx_feed_items_source
                    ON feed_items(source_id);
                CREATE INDEX IF NOT EXISTS idx_feed_items_status
                    ON feed_items(send_status);
                """
            )

    def set_setting(self, key: str, value: str) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO settings(key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = excluded.updated_at
                """,
                (key, value, utc_now()),
            )

    def get_setting(self, key: str) -> str | None:
        with self.connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return row["value"] if row else None

    def add_source(
        self,
        *,
        name: str,
        source_type: str,
        handle: str | None,
        feed_url: str | None,
        candidate_urls: list[str],
        active_url: str | None,
        route_params: str | None,
    ) -> int:
        now = utc_now()
        with self.connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO feed_sources(
                    name, source_type, handle, feed_url, candidate_urls_json,
                    active_url, route_params, enabled, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    name,
                    source_type,
                    handle,
                    feed_url,
                    json.dumps(candidate_urls),
                    active_url,
                    route_params,
                    now,
                    now,
                ),
            )
            return int(cursor.lastrowid)

    def get_source_by_name(self, name: str) -> FeedSource | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM feed_sources WHERE name = ?", (name,)
            ).fetchone()
            return self._row_to_source(row) if row else None

    def list_sources(self, enabled_only: bool = False) -> list[FeedSource]:
        sql = "SELECT * FROM feed_sources"
        if enabled_only:
            sql += " WHERE enabled = 1"
        sql += " ORDER BY name"
        with self.connect() as conn:
            return [self._row_to_source(row) for row in conn.execute(sql).fetchall()]

    def set_source_enabled(self, name: str, enabled: bool) -> bool:
        with self.connect() as conn:
            cursor = conn.execute(
                """
                UPDATE feed_sources
                SET enabled = ?, updated_at = ?
                WHERE name = ?
                """,
                (1 if enabled else 0, utc_now(), name),
            )
            return cursor.rowcount > 0

    def remove_source(self, name: str) -> bool:
        with self.connect() as conn:
            cursor = conn.execute("DELETE FROM feed_sources WHERE name = ?", (name,))
            return cursor.rowcount > 0

    def mark_source_checked(
        self,
        source_id: int,
        *,
        success: bool,
        active_url: str | None = None,
        error: str | None = None,
    ) -> None:
        now = utc_now()
        with self.connect() as conn:
            if success:
                conn.execute(
                    """
                    UPDATE feed_sources
                    SET last_checked_at = ?, last_success_at = ?, last_error = NULL,
                        active_url = COALESCE(?, active_url), updated_at = ?
                    WHERE id = ?
                    """,
                    (now, now, active_url, now, source_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE feed_sources
                    SET last_checked_at = ?, last_error = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (now, error, now, source_id),
                )

    def upsert_seen_item(
        self,
        *,
        source_id: int,
        source_name: str,
        external_id: str,
        link: str,
        dedupe_key: str,
        title: str,
        content: str,
        published_at: str | None,
        send_status: str,
        send_error: str | None = None,
    ) -> bool:
        with self.connect() as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO feed_items(
                        source_id, source_name, external_id, link, dedupe_key,
                        title, content, published_at, first_seen_at, send_status,
                        send_error
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        source_id,
                        source_name,
                        external_id,
                        link,
                        dedupe_key,
                        title,
                        content,
                        published_at,
                        utc_now(),
                        send_status,
                        send_error,
                    ),
                )
                return True
            except sqlite3.IntegrityError:
                return False

    def get_item_status(self, dedupe_key: str) -> str | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT send_status FROM feed_items WHERE dedupe_key = ?",
                (dedupe_key,),
            ).fetchone()
            return row["send_status"] if row else None

    def mark_item_sent(self, dedupe_key: str) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE feed_items
                SET send_status = 'sent', sent_at = ?, send_error = NULL
                WHERE dedupe_key = ?
                """,
                (utc_now(), dedupe_key),
            )

    def mark_item_failed(self, dedupe_key: str, error: str) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE feed_items
                SET send_status = 'failed', send_error = ?
                WHERE dedupe_key = ?
                """,
                (error, dedupe_key),
            )

    def today_sent_count(self) -> int:
        prefix = utc_now()[:10]
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS count FROM feed_items
                WHERE send_status = 'sent' AND sent_at LIKE ?
                """,
                (f"{prefix}%",),
            ).fetchone()
            return int(row["count"])

    def last_run_summary(self) -> str | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT run_type, status, message, finished_at
                FROM run_logs
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
            if not row:
                return None
            return f"{row['finished_at'] or '-'} {row['run_type']} {row['status']}: {row['message'] or ''}"

    def create_run_log(self, run_type: str) -> int:
        with self.connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO run_logs(run_type, started_at, status)
                VALUES (?, ?, 'running')
                """,
                (run_type, utc_now()),
            )
            return int(cursor.lastrowid)

    def finish_run_log(self, run_id: int, status: str, message: str) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE run_logs
                SET finished_at = ?, status = ?, message = ?
                WHERE id = ?
                """,
                (utc_now(), status, message, run_id),
            )

    def _row_to_source(self, row: sqlite3.Row) -> FeedSource:
        return FeedSource(
            id=int(row["id"]),
            name=row["name"],
            source_type=row["source_type"],
            handle=row["handle"],
            feed_url=row["feed_url"],
            candidate_urls=json.loads(row["candidate_urls_json"] or "[]"),
            active_url=row["active_url"],
            route_params=row["route_params"],
            enabled=bool(row["enabled"]),
            last_checked_at=row["last_checked_at"],
            last_success_at=row["last_success_at"],
            last_error=row["last_error"],
        )

