from __future__ import annotations

import asyncio
import logging

from .config import Settings
from .db import Database
from .feeds import build_rsshub_urls, dedupe_key, validate_http_url
from .feeds import normalize_handle
from .feeds import FeedFetcher
from .models import (
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SEEN_ONLY,
    STATUS_SENT,
    SOURCE_CUSTOM_FEED,
    SOURCE_X_RSSHUB,
    FeedSource,
    ParsedFeedItem,
)
from .publisher import TelegramPublisher

logger = logging.getLogger(__name__)


class WatcherService:
    def __init__(self, settings: Settings, db: Database, publisher: TelegramPublisher | None):
        self.settings = settings
        self.db = db
        self.publisher = publisher
        self.fetcher = FeedFetcher(settings.request_timeout_seconds)

    async def add_x_source(self, handle: str, route_params: str | None = None) -> tuple[int, int, str]:
        normalized = normalize_handle(handle)
        if self.db.get_source_by_name(normalized):
            raise ValueError(f"source already exists: {normalized}")
        urls = build_rsshub_urls(self.settings.rsshub_base_urls, normalized, route_params)
        result = await self._fetch_urls_for_initial_sync(normalized, urls)
        source_id = self.db.add_source(
            name=normalized,
            source_type=SOURCE_X_RSSHUB,
            handle=normalized,
            feed_url=None,
            candidate_urls=urls,
            active_url=result.url,
            route_params=route_params,
        )
        self._record_initial_items(source_id, normalized, result.items)
        self.db.mark_source_checked(source_id, success=True, active_url=result.url)
        return source_id, len(result.items), result.url

    async def add_custom_feed(self, name: str, feed_url: str) -> tuple[int, int, str]:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("feed name cannot be empty")
        if self.db.get_source_by_name(clean_name):
            raise ValueError(f"source already exists: {clean_name}")
        clean_url = validate_http_url(feed_url)
        result = await self._fetch_urls_for_initial_sync(clean_name, [clean_url])
        source_id = self.db.add_source(
            name=clean_name,
            source_type=SOURCE_CUSTOM_FEED,
            handle=None,
            feed_url=clean_url,
            candidate_urls=[clean_url],
            active_url=result.url,
            route_params=None,
        )
        self._record_initial_items(source_id, clean_name, result.items)
        self.db.mark_source_checked(source_id, success=True, active_url=result.url)
        return source_id, len(result.items), result.url

    async def check_all_sources(self) -> tuple[int, int]:
        run_id = self.db.create_run_log("scheduled_check")
        pushed = 0
        failed = 0
        try:
            for source in self.db.list_sources(enabled_only=True):
                try:
                    pushed += await self.check_source(source.name)
                except Exception as exc:  # noqa: BLE001
                    failed += 1
                    logger.exception("source check failed for %s", source.name)
                    self.db.mark_source_checked(source.id, success=False, error=str(exc))
                await asyncio.sleep(self.settings.source_request_gap_seconds)
            status = "success" if failed == 0 else "partial"
            self.db.finish_run_log(run_id, status, f"pushed={pushed}, failed_sources={failed}")
        except Exception as exc:  # noqa: BLE001
            self.db.finish_run_log(run_id, "failed", str(exc))
            raise
        return pushed, failed

    async def check_source(self, name: str) -> int:
        source = self.get_source(name)
        if not source:
            raise ValueError(f"source not found: {name}")
        if not source.enabled:
            raise ValueError(f"source is paused: {name}")

        result = await self.fetcher.fetch_first_available(source)
        self.db.mark_source_checked(source.id, success=True, active_url=result.url)

        pushed = 0
        for item in reversed(result.items):
            key = dedupe_key(source.id, item.external_id, item.link)
            status = self.db.get_item_status(key)
            if status == STATUS_SENT or status == STATUS_SEEN_ONLY:
                continue
            inserted = self.db.upsert_seen_item(
                source_id=source.id,
                source_name=source.name,
                external_id=item.external_id,
                link=item.link,
                dedupe_key=key,
                title=item.title,
                content=item.content,
                published_at=item.published_at,
                send_status=STATUS_PENDING,
            )
            if not inserted and self.db.get_item_status(key) == STATUS_SENT:
                continue
            try:
                await self._publish(source, item)
                self.db.mark_item_sent(key)
                pushed += 1
            except Exception as exc:  # noqa: BLE001
                self.db.mark_item_failed(key, str(exc))
                raise
        return pushed

    async def push_latest(self, handle: str) -> int:
        normalized = handle.strip().removeprefix("@")
        if not normalized:
            raise ValueError("handle cannot be empty")
        urls = build_rsshub_urls(self.settings.rsshub_base_urls, normalized, None)
        result = await self._fetch_urls_for_initial_sync(normalized, urls)
        if not result.items:
            raise ValueError(f"No items found for @{normalized}")

        source = FeedSource(
            id=0,
            name=normalized,
            source_type=SOURCE_X_RSSHUB,
            handle=normalized,
            feed_url=None,
            candidate_urls=urls,
            active_url=result.url,
            route_params=None,
            enabled=True,
            last_checked_at=None,
            last_success_at=None,
            last_error=None,
        )
        await self._publish(source, result.items[0])
        return 1

    def set_channel(self, channel: str) -> None:
        self.db.set_setting("telegram_channel", channel.strip())

    def get_source(self, name_or_handle: str) -> FeedSource | None:
        name = name_or_handle.strip()
        source = self.db.get_source_by_name(name)
        if source:
            return source
        if name.startswith("@"):
            return self.db.get_source_by_name(name.removeprefix("@"))
        return None

    def remove_source(self, name_or_handle: str) -> bool:
        source = self.get_source(name_or_handle)
        if not source:
            return False
        return self.db.remove_source(source.name)

    def set_source_enabled(self, name_or_handle: str, enabled: bool) -> bool:
        source = self.get_source(name_or_handle)
        if not source:
            return False
        return self.db.set_source_enabled(source.name, enabled)

    def get_channel(self) -> str | None:
        return self.db.get_setting("telegram_channel") or self.settings.telegram_default_channel

    async def test_channel(self) -> None:
        channel = self.get_channel()
        if not channel:
            raise ValueError("Telegram channel is not configured")
        if not self.publisher:
            raise ValueError("Telegram publisher is not configured")
        await self.publisher.send_test(channel)

    def list_sources_text(self) -> str:
        sources = self.db.list_sources()
        if not sources:
            return "暂无监控 source。"
        lines = []
        for source in sources:
            state = "启用" if source.enabled else "暂停"
            last_success = source.last_success_at or "-"
            error = f" | 错误：{source.last_error}" if source.last_error else ""
            active = source.active_url or source.feed_url or "-"
            lines.append(
                f"- {source.name} [{source.source_type}] {state}\n"
                f"  最近成功：{last_success}\n"
                f"  URL：{active}{error}"
            )
        return "\n".join(lines)

    def status_text(self) -> str:
        sources = self.db.list_sources()
        enabled = [source for source in sources if source.enabled]
        return (
            "Feed-to-Telegram Watcher 状态\n\n"
            f"频道：{self.get_channel() or '未设置'}\n"
            f"Source：{len(sources)} 个，启用 {len(enabled)} 个\n"
            f"今日已推送：{self.db.today_sent_count()}\n"
            f"RSSHub：{', '.join(self.settings.rsshub_base_urls)}\n"
            f"最近任务：{self.db.last_run_summary() or '-'}"
        )

    async def _fetch_urls_for_initial_sync(self, source_name: str, urls: list[str]):
        pseudo_source = FeedSource(
            id=0,
            name=source_name,
            source_type=SOURCE_CUSTOM_FEED,
            handle=None,
            feed_url=urls[0] if urls else None,
            candidate_urls=urls,
            active_url=None,
            route_params=None,
            enabled=True,
            last_checked_at=None,
            last_success_at=None,
            last_error=None,
        )
        return await self.fetcher.fetch_first_available(pseudo_source)

    def _record_initial_items(
        self,
        source_id: int,
        source_name: str,
        items: list[ParsedFeedItem],
    ) -> None:
        for item in items:
            self.db.upsert_seen_item(
                source_id=source_id,
                source_name=source_name,
                external_id=item.external_id,
                link=item.link,
                dedupe_key=dedupe_key(source_id, item.external_id, item.link),
                title=item.title,
                content=item.content,
                published_at=item.published_at,
                send_status=STATUS_SEEN_ONLY,
            )

    async def _publish(self, source: FeedSource, item: ParsedFeedItem) -> None:
        channel = self.get_channel()
        if not channel:
            raise ValueError("Telegram channel is not configured")
        if not self.publisher:
            raise ValueError("Telegram publisher is not configured")
        await self.publisher.send_item(channel, source, item)
