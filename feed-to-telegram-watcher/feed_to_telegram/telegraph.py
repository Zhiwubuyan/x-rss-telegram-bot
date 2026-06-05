from __future__ import annotations

import html as html_mod
import logging
import re
from datetime import datetime

import aiohttp

logger = logging.getLogger(__name__)

API_BASE = "https://api.telegra.ph"
UPLOAD_URL = "https://telegra.ph/upload"
DEFAULT_SHORT_NAME = "FeedWatcher"


class TelegraphClient:
    def __init__(self, access_token: str | None = None):
        self.access_token = access_token

    async def ensure_account(self, short_name: str = DEFAULT_SHORT_NAME) -> str:
        if self.access_token:
            return self.access_token
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{API_BASE}/createAccount",
                json={"short_name": short_name},
            ) as resp:
                data = await resp.json()
                if not data.get("ok"):
                    raise RuntimeError(f"Telegraph createAccount failed: {data}")
                self.access_token = data["result"]["access_token"]
                logger.info("Telegraph account created, token: %s", self.access_token)
                return self.access_token

    async def _upload_image(self, image_url: str) -> str | None:
        """Download image and upload to Telegraph, return telegra.ph URL or None on failure."""
        try:
            async with aiohttp.ClientSession() as session:
                # Download image
                async with session.get(image_url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status != 200:
                        logger.warning("Failed to download image %s: HTTP %s", image_url, resp.status)
                        return None
                    content_type = resp.content_type or "image/jpeg"
                    ext = content_type.split("/")[-1].split(";")[0]
                    if ext not in ("jpeg", "jpg", "png", "gif", "webp"):
                        ext = "jpg"
                    image_data = await resp.read()

                # Upload to Telegraph
                form = aiohttp.FormData()
                form.add_field("file", image_data, filename=f"image.{ext}", content_type=content_type)
                async with session.post(UPLOAD_URL, data=form) as upload_resp:
                    data = await upload_resp.json()
                    if isinstance(data, list) and data and "src" in data[0]:
                        return "https://telegra.ph" + data[0]["src"]
                    logger.warning("Telegraph upload returned unexpected: %s", data)
                    return None
        except Exception:
            logger.warning("Failed to upload image %s to Telegraph", image_url, exc_info=True)
            return None

    async def create_page(
        self,
        title: str,
        content: str,
        author_name: str = "",
        author_url: str = "",
        images: list[str] | None = None,
        author_avatar: str | None = None,
        source_name: str = "",
    ) -> str:
        """创建 Telegraph 页面（即时预览页面）"""
        # 上传图片到 Telegraph
        telegraph_images = []
        if images:
            for img_url in images:
                uploaded = await self._upload_image(img_url)
                telegraph_images.append(uploaded if uploaded else img_url)

        # 上传头像
        avatar_url = None
        if author_avatar:
            avatar_url = await self._upload_image(author_avatar)
            if not avatar_url:
                avatar_url = author_avatar

        # 生成页面内容节点
        nodes = _build_page_nodes(
            content=content,
            images=telegraph_images or images,
            author_avatar=avatar_url,
            author_name=title.split(" (")[0] if " (" in title else title,
            source_name=source_name,
            link=author_url,
        )

        # 构建 payload
        payload: dict = {
            "access_token": self.access_token,
            "title": title[:256],
            "content": nodes,
        }

        # 设置作者信息（使用发布日期作为作者名称）
        if author_name:
            payload["author_name"] = author_name[:128]
        if author_url:
            payload["author_url"] = author_url[:512]

        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{API_BASE}/createPage",
                json=payload,
            ) as resp:
                data = await resp.json()
                if not data.get("ok"):
                    raise RuntimeError(f"Telegraph createPage failed: {data}")
                return data["result"]["url"]


def _generate_summary(content: str, author_name: str) -> str:
    """生成 AI 摘要（取前 1-2 句）"""
    if not content:
        return f"{author_name} 发布了新内容"

    # 清理内容
    clean = _strip_html(content)

    # 取前 150 个字符
    max_len = 150
    if len(clean) <= max_len:
        summary = clean
    else:
        # 在句号、问号、感叹号处截断
        truncated = clean[:max_len]
        # 找到最后一个句号、问号、感叹号
        last_period = max(
            truncated.rfind("。"),
            truncated.rfind("！"),
            truncated.rfind("？"),
            truncated.rfind("."),
            truncated.rfind("!"),
            truncated.rfind("?"),
        )
        if last_period > max_len * 0.5:  # 如果截断点在中间位置之后
            summary = truncated[:last_period + 1]
        else:
            summary = truncated + "..."

    return f"{author_name} {summary}"


def _build_page_nodes(
    content: str,
    images: list[str] | None = None,
    author_avatar: str | None = None,
    author_name: str = "",
    source_name: str = "",
    link: str = "",
) -> list:
    """构建 Telegraph 页面节点"""
    nodes = []

    # 1. AI 摘要框（blockquote）
    summary = _generate_summary(content, author_name)
    nodes.append({
        "tag": "blockquote",
        "children": [
            {"tag": "i", "children": [summary]},
            "\n",
            {"tag": "i", "children": ["Cocoon AI Summary"]},
        ]
    })

    # 2. 查看完整讨论串链接
    if link:
        nodes.append({
            "tag": "p",
            "children": [{
                "tag": "a",
                "attrs": {"href": link},
                "children": ["查看完整讨论串"]
            }]
        })

    # 3. 媒体图片
    if images:
        for img_url in images:
            nodes.append({
                "tag": "figure",
                "children": [{
                    "tag": "img",
                    "attrs": {"src": img_url}
                }]
            })

    # 4. 关于作者板块
    nodes.append({"tag": "h3", "children": ["关于作者"]})

    # 作者头像（大图）
    if author_avatar:
        nodes.append({
            "tag": "figure",
            "children": [{
                "tag": "img",
                "attrs": {"src": author_avatar}
            }]
        })

    # 作者名称
    if author_name:
        nodes.append({"tag": "p", "children": [{"tag": "strong", "children": [author_name]}]})

    # 5. 底部链接
    if link:
        nodes.append({
            "tag": "p",
            "children": [{
                "tag": "a",
                "attrs": {"href": link},
                "children": ["查看完整讨论串"]
            }]
        })

    return nodes or [{"tag": "p", "children": [_strip_html(content)[:4000]]}]


def _strip_html(value: str) -> str:
    """去除 HTML 标签"""
    without_tags = re.sub(r"<[^>]+>", " ", value)
    decoded = html_mod.unescape(without_tags)
    return re.sub(r"\s+", " ", decoded).strip()
