from __future__ import annotations

import hashlib
import html
import re
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

import aiohttp
import feedparser

from .models import FeedSource, FetchResult, ParsedFeedItem


TAG_RE = re.compile(r"<[^>]+>")
WHITESPACE_RE = re.compile(r"\s+")
IMG_SRC_RE = re.compile(r'<img[^>]+src=["\']([^"\']+)["\']', re.IGNORECASE)
# 匹配 Twitter 头像 URL（包含 profile_images）
AVATAR_RE = re.compile(r'<img[^>]+src=["\']([^"\']*profile_images[^"\']+)["\']', re.IGNORECASE)
# 匹配 Twitter 媒体 URL（包含 media 或 ext_tw_video_thumb）
MEDIA_RE = re.compile(r'<img[^>]+src=["\']([^"\']*(?:media|ext_tw_video_thumb)[^"\']+)["\']', re.IGNORECASE)


def normalize_handle(handle: str) -> str:
    clean = handle.strip().removeprefix("@").strip()
    if not clean:
        raise ValueError("X handle cannot be empty")
    if not re.fullmatch(r"[A-Za-z0-9_]{1,30}", clean):
        raise ValueError("X handle may only contain letters, numbers, and underscore")
    return clean


def validate_http_url(url: str) -> str:
    clean = url.strip()
    parsed = urlparse(clean)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("feed_url must be an http/https URL")
    return clean


def build_rsshub_urls(base_urls: list[str], handle: str, route_params: str | None) -> list[str]:
    normalized = normalize_handle(handle)
    suffix = f"/twitter/user/{normalized}"
    if route_params:
        suffix = f"{suffix}/{route_params.strip().lstrip('/')}"
    return [f"{base.rstrip('/')}{suffix}" for base in base_urls]


def dedupe_key(source_id: int, external_id: str, link: str) -> str:
    identity = external_id or link
    return hashlib.sha256(f"{source_id}:{identity}".encode("utf-8")).hexdigest()


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    without_tags = TAG_RE.sub(" ", value)
    decoded = html.unescape(without_tags)
    return WHITESPACE_RE.sub(" ", decoded).strip()


def parse_datetime(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(value).isoformat()
    except (TypeError, ValueError, IndexError, OverflowError):
        return value


def _extract_images(html_str: str) -> list[str]:
    return IMG_SRC_RE.findall(html_str)


def _extract_author_avatar(html_str: str) -> str | None:
    """从 RSSHub HTML 中提取作者头像 URL"""
    matches = AVATAR_RE.findall(html_str)
    if matches:
        # 返回第一个匹配的头像 URL，去掉可能的查询参数中的尺寸限制
        avatar_url = matches[0]
        # 将头像 URL 转换为原始大小（去掉 _normal、_bigger 等后缀）
        avatar_url = re.sub(r'_(normal|bigger|mini|200x200)\.', '.', avatar_url)
        return avatar_url
    return None


def _extract_media_images(html_str: str) -> list[str]:
    """从 RSSHub HTML 中提取媒体图片 URL（排除头像）"""
    all_imgs = IMG_SRC_RE.findall(html_str)
    media_imgs = []
    for img_url in all_imgs:
        # 排除头像 URL 和小图标
        if 'profile_images' in img_url or 'emoji' in img_url:
            continue
        # 只保留 media 和 ext_tw_video_thumb 相关的图片
        if 'media' in img_url or 'ext_tw_video_thumb' in img_url:
            media_imgs.append(img_url)
    return media_imgs


def _extract_author_info_from_html(html_str: str) -> dict:
    """从 RSSHub HTML 中提取作者信息"""
    info = {}

    # 提取头像
    avatar = _extract_author_avatar(html_str)
    if avatar:
        info['avatar'] = avatar

    # 尝试提取作者名称（通常在头像后面的 <strong> 或文本中）
    # RSSHub 格式：<img ... avatar ...> Author Name: tweet text
    name_match = re.search(r'<img[^>]+profile_images[^>]+>\s*(?:<[^>]+>)*\s*([^<:]+)', html_str)
    if name_match:
        name = name_match.group(1).strip()
        if name and len(name) < 50:  # 合理的名称长度
            info['name'] = name

    return info


def parse_feed(raw_xml: bytes | str) -> list[ParsedFeedItem]:
    parsed = feedparser.parse(raw_xml)
    if parsed.bozo and not parsed.entries:
        raise ValueError(f"Feed parse failed: {parsed.bozo_exception}")

    items: list[ParsedFeedItem] = []
    for entry in parsed.entries:
        title = clean_text(getattr(entry, "title", ""))
        link = getattr(entry, "link", "") or ""
        external_id = (
            getattr(entry, "id", "")
            or getattr(entry, "guid", "")
            or link
            or hashlib.sha256(repr(entry).encode("utf-8")).hexdigest()
        )
        summary = getattr(entry, "summary", "") or getattr(entry, "description", "")
        raw_html = summary
        if getattr(entry, "content", None):
            raw_html = " ".join(part.get("value", "") for part in entry.content)
        raw_html = raw_html or summary

        # 提取媒体图片（排除头像）
        images = _extract_media_images(raw_html)
        # 如果没有媒体图片，使用旧的提取方式
        if not images:
            images = _extract_images(raw_html)

        content = clean_text(raw_html) or title
        published = (
            getattr(entry, "published", None)
            or getattr(entry, "updated", None)
            or getattr(entry, "created", None)
        )
        published_at = parse_datetime(published)

        if not title and content:
            title = content[:120]
        if not link:
            link = external_id

        # 提取作者信息
        author_name = None
        author_handle = None
        author_avatar = None

        # 从 entry.author 提取作者名称
        raw_author = getattr(entry, "author", None)
        if raw_author:
            author_name = clean_text(raw_author)

        # 从 HTML 中提取作者信息
        author_info = _extract_author_info_from_html(raw_html)
        if not author_name and author_info.get('name'):
            author_name = author_info['name']
        author_avatar = author_info.get('avatar')

        # 从链接中提取作者 handle（格式：https://x.com/{handle}/status/{id}）
        if link:
            handle_match = re.search(r'(?:x\.com|twitter\.com)/([A-Za-z0-9_]+)/status', link)
            if handle_match:
                author_handle = handle_match.group(1)

        items.append(
            ParsedFeedItem(
                external_id=str(external_id),
                link=str(link),
                title=title,
                content=content,
                published_at=published_at,
                images=images or None,
                author_name=author_name,
                author_handle=author_handle,
                author_avatar=author_avatar,
            )
        )
    return items


class FeedFetcher:
    def __init__(self, timeout_seconds: int):
        self.timeout_seconds = timeout_seconds

    async def fetch_first_available(self, source: FeedSource) -> FetchResult:
        urls = self._candidate_order(source)
        errors: list[str] = []
        for url in urls:
            try:
                raw = await self._fetch_url(url)
                items = parse_feed(raw)
                if not items:
                    raise ValueError("feed contains no items")
                return FetchResult(url=url, items=items)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{url}: {exc}")
        raise RuntimeError("All feed URLs failed: " + " | ".join(errors))

    async def _fetch_url(self, url: str) -> bytes:
        timeout = aiohttp.ClientTimeout(total=self.timeout_seconds)
        headers = {
            "User-Agent": "Feed-to-Telegram-Watcher/0.1 (+https://github.com/)"
        }
        async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
            async with session.get(url) as response:
                if response.status >= 400:
                    raise RuntimeError(f"HTTP {response.status}")
                return await response.read()

    def _candidate_order(self, source: FeedSource) -> list[str]:
        urls = list(source.candidate_urls)
        if source.feed_url and source.feed_url not in urls:
            urls.append(source.feed_url)
        if source.active_url and source.active_url in urls:
            urls.remove(source.active_url)
            urls.insert(0, source.active_url)
        if not urls:
            raise ValueError(f"source {source.name} has no feed URL")
        return urls

