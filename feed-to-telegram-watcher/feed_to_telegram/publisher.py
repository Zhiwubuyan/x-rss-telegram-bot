from __future__ import annotations

import html
import logging
import re

from telegram import Bot, InputMediaPhoto

from .models import FeedSource, ParsedFeedItem
from .telegraph import TelegraphClient

logger = logging.getLogger(__name__)


def _convert_to_fxtwitter(link: str) -> str:
    """将 Twitter/X 链接转换为 FxTwitter 链接"""
    if not link:
        return link
    # 支持 x.com 和 twitter.com
    return re.sub(r'https?://(?:x\.com|twitter\.com)', 'https://fxtwitter.com', link)


class TelegramPublisher:
    def __init__(self, token: str, max_message_length: int, telegraph: TelegraphClient | None = None):
        self.bot = Bot(token=token)
        self.max_message_length = max_message_length
        self.telegraph = telegraph

    async def send_item(self, chat_id: str, source: FeedSource, item: ParsedFeedItem) -> None:
        """发送推文到 Telegram 频道"""
        # 格式化消息
        caption = self.format_message(source, item)
        images = item.images or []

        if images:
            try:
                # 发送第一张图片作为主图（带 caption）
                first_photo = images[0]
                await self.bot.send_photo(
                    chat_id=chat_id,
                    photo=first_photo,
                    caption=caption,
                    parse_mode="HTML",
                )
                # 如果有多张图片，发送相册（最多 10 张）
                if len(images) > 1:
                    media = [InputMediaPhoto(media=url) for url in images[1:10]]
                    await self.bot.send_media_group(chat_id=chat_id, media=media)
                return
            except Exception:
                logger.warning("Failed to send photo, falling back to text", exc_info=True)

        # 无图片或图片发送失败，发送纯文本（启用链接预览）
        await self.bot.send_message(
            chat_id=chat_id,
            text=caption,
            parse_mode="HTML",
            disable_web_page_preview=False,  # 启用链接预览
        )

    async def send_test(self, chat_id: str) -> None:
        """发送测试消息"""
        await self.bot.send_message(chat_id=chat_id, text="Feed-to-Telegram Watcher 测试消息")

    def format_message(self, source: FeedSource, item: ParsedFeedItem) -> str:
        """格式化 Telegram 消息（FxTwitter 风格）"""
        # 构建 FxTwitter 链接
        fxtwitter_link = _convert_to_fxtwitter(item.link)

        # 获取作者信息
        handle = item.author_handle or source.handle or source.name
        author_name = item.author_name or handle

        # 截断正文内容
        body = item.content or item.title
        body = self._truncate(body, max(500, self.max_message_length - 1000))

        # HTML 转义
        safe_source_name = html.escape(source.name)
        safe_link = html.escape(fxtwitter_link)
        safe_author_name = html.escape(author_name)
        safe_handle = html.escape(handle)
        safe_body = html.escape(body)

        # 构建消息（FxTwitter 风格）
        # 第一行：分类标题（加粗）
        lines = [f"<b>{safe_source_name}</b>"]
        lines.append("")

        # 第二行：FxTwitter 链接（会自动生成链接预览）
        lines.append(f'<a href="{safe_link}">{safe_link}</a>')
        lines.append("")

        # 第三行：引用框
        blockquote_lines = []
        blockquote_lines.append("<blockquote>")
        blockquote_lines.append("<b>FxTwitter</b>")
        blockquote_lines.append(f"<b>{safe_author_name} (@{safe_handle})</b>")
        blockquote_lines.append("")
        blockquote_lines.append(safe_body)
        blockquote_lines.append("</blockquote>")

        lines.extend(blockquote_lines)

        message = "\n".join(lines)
        return self._truncate(message, self.max_message_length)

    def _truncate(self, text: str, limit: int) -> str:
        """截断文本并添加省略号"""
        if len(text) <= limit:
            return text
        return text[: max(0, limit - 1)].rstrip() + "…"
