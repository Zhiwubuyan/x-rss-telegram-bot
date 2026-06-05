from pathlib import Path

import pytest

from feed_to_telegram.config import Settings
from feed_to_telegram.db import Database
from feed_to_telegram.models import STATUS_SEEN_ONLY
from feed_to_telegram.service import WatcherService


@pytest.mark.asyncio
async def test_add_custom_feed_records_initial_items(monkeypatch, tmp_path: Path):
    settings = Settings(
        telegram_bot_token="",
        telegram_default_channel=None,
        rsshub_base_urls=["https://rsshub.app"],
        poll_interval_seconds=300,
        request_timeout_seconds=20,
        source_request_gap_seconds=0,
        max_message_length=3500,
        database_path=tmp_path / "bot.db",
        log_level="INFO",
    )
    db = Database(settings.database_path)
    service = WatcherService(settings, db, None)

    async def fake_fetch(_source):
        from feed_to_telegram.models import FetchResult, ParsedFeedItem

        return FetchResult(
            url="https://example.com/feed.xml",
            items=[
                ParsedFeedItem(
                    external_id="1",
                    link="https://example.com/1",
                    title="One",
                    content="One body",
                    published_at=None,
                )
            ],
        )

    monkeypatch.setattr(service.fetcher, "fetch_first_available", fake_fetch)

    source_id, count, url = await service.add_custom_feed(
        "example", "https://example.com/feed.xml"
    )

    assert source_id == 1
    assert count == 1
    assert url == "https://example.com/feed.xml"
    assert db.list_sources()[0].name == "example"
    assert service.get_source("example") is not None

    with db.connect() as conn:
        row = conn.execute("SELECT send_status FROM feed_items").fetchone()
        assert row["send_status"] == STATUS_SEEN_ONLY


def test_handle_alias_management(tmp_path: Path):
    settings = Settings(
        telegram_bot_token="",
        telegram_default_channel=None,
        rsshub_base_urls=["https://rsshub.app"],
        poll_interval_seconds=300,
        request_timeout_seconds=20,
        source_request_gap_seconds=0,
        max_message_length=3500,
        database_path=tmp_path / "bot.db",
        log_level="INFO",
    )
    db = Database(settings.database_path)
    db.add_source(
        name="sama",
        source_type="x_rsshub",
        handle="sama",
        feed_url=None,
        candidate_urls=["https://rsshub.app/twitter/user/sama"],
        active_url="https://rsshub.app/twitter/user/sama",
        route_params=None,
    )
    service = WatcherService(settings, db, None)

    assert service.get_source("@sama") is not None
    assert service.set_source_enabled("@sama", False) is True
    assert db.get_source_by_name("sama").enabled is False
    assert service.remove_source("@sama") is True
    assert db.get_source_by_name("sama") is None
