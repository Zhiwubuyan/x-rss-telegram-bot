from __future__ import annotations

from dataclasses import dataclass


SOURCE_X_RSSHUB = "x_rsshub"
SOURCE_CUSTOM_FEED = "custom_feed"

STATUS_SEEN_ONLY = "seen_only"
STATUS_PENDING = "pending"
STATUS_SENT = "sent"
STATUS_FAILED = "failed"


@dataclass(frozen=True)
class FeedSource:
    id: int
    name: str
    source_type: str
    handle: str | None
    feed_url: str | None
    candidate_urls: list[str]
    active_url: str | None
    route_params: str | None
    enabled: bool
    last_checked_at: str | None
    last_success_at: str | None
    last_error: str | None


@dataclass(frozen=True)
class ParsedFeedItem:
    external_id: str
    link: str
    title: str
    content: str
    published_at: str | None
    images: list[str] | None = None
    # 作者信息（用于 Telegraph 页面和消息格式）
    author_name: str | None = None      # 推主昵称
    author_handle: str | None = None    # 推主账号（不含@）
    author_avatar: str | None = None    # 推主头像 URL
    author_bio: str | None = None       # 推主 Bio
    author_followers: str | None = None # 粉丝数（格式化后）
    author_following: str | None = None # 关注数
    author_tweets: str | None = None    # 推文数
    author_joined: str | None = None    # 注册时间


@dataclass(frozen=True)
class FetchResult:
    url: str
    items: list[ParsedFeedItem]

