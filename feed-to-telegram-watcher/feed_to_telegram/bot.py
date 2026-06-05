from __future__ import annotations

import logging

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

from .service import WatcherService

logger = logging.getLogger(__name__)


HELP_TEXT = """📋 所有命令用法：

/start - 查看简介

/help - 查看所有命令用法

/set_channel <频道名>
设置推送频道。
示例：/set_channel @my_channel

/test_channel
向已设置的频道发送测试消息，验证权限是否正常。

/add_x <用户名> [分类名称] [路由参数]
添加 X/Twitter 账号监控。
示例：/add_x elonmusk 投资
示例：/add_x naval excludeReplies=1

/add_feed <名称> <RSS地址>
添加自定义 RSS/Atom feed。
示例：/add_feed python https://blog.python.org/feeds/posts/default?alt=rss

/remove <名称>
删除某个监控源。
示例：/remove elonmusk

/list
查看当前所有监控源的状态。

/pause <名称>
暂停某个监控源。
示例：/pause elonmusk

/resume <名称>
恢复某个已暂停的监控源。
示例：/resume elonmusk

/check <名称>
手动触发某个监控源的检查，用于调试。
示例：/check elonmusk

/status
查看频道、监控源数量、今日推送数等运行状态。

/latest <用户名>
立即推送该 X 账号的最新一条推文（用于调试）。
示例：/latest elonmusk

💡 消息格式说明：
推送消息使用 FxTwitter 风格格式：
• 分类标题（加粗）
• FxTwitter 链接（自动生成链接预览）
• 引用框（包含作者信息和推文内容）
• 图片（如果有）
"""


class TelegramBotApp:
    def __init__(self, token: str, service: WatcherService):
        self.token = token
        self.service = service

    def build(self) -> Application:
        app = Application.builder().token(self.token).build()
        app.add_handler(CommandHandler("start", self.start))
        app.add_handler(CommandHandler("help", self.help))
        app.add_handler(CommandHandler("set_channel", self.set_channel))
        app.add_handler(CommandHandler("test_channel", self.test_channel))
        app.add_handler(CommandHandler("add_x", self.add_x))
        app.add_handler(CommandHandler("add_feed", self.add_feed))
        app.add_handler(CommandHandler("remove", self.remove))
        app.add_handler(CommandHandler("list", self.list_sources))
        app.add_handler(CommandHandler("pause", self.pause))
        app.add_handler(CommandHandler("resume", self.resume))
        app.add_handler(CommandHandler("check", self.check))
        app.add_handler(CommandHandler("latest", self.latest))
        app.add_handler(CommandHandler("status", self.status))
        return app

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._reply(
            update,
            "👋 欢迎使用 Feed-to-Telegram Watcher！\n\n"
            "我可以帮你监控 X/Twitter 账号或任意 RSS/Atom feed，有新内容时自动推送到你的 Telegram 频道。\n\n"
            "快速开始：\n"
            "1. /set_channel 设置推送频道\n"
            "2. /add_x 添加 X 账号，或 /add_feed 添加 RSS 源\n"
            "3. 之后我会自动检查并推送新内容\n\n"
            "发送 /help 查看所有命令的详细用法。",
        )

    async def help(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._reply(update, HELP_TEXT)

    async def set_channel(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not context.args:
            await self._reply(update, "用法：/set_channel <chat_id_or_username>")
            return
        channel = context.args[0]
        self.service.set_channel(channel)
        try:
            await self.service.test_channel()
            await self._reply(update, f"已设置频道：{channel}\n测试消息已发送，权限正常。")
        except Exception as exc:  # noqa: BLE001
            await self._reply(update, f"已保存频道：{channel}\n但测试发送失败：{exc}")

    async def test_channel(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        try:
            await self.service.test_channel()
            await self._reply(update, "测试消息已发送。")
        except Exception as exc:  # noqa: BLE001
            await self._reply(update, f"测试失败：{exc}")

    async def add_x(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not context.args:
            await self._reply(update, "用法：/add_x <x_handle> [route_params]")
            return
        handle = context.args[0]
        route_params = " ".join(context.args[1:]).strip() or None
        try:
            _, count, url = await self.service.add_x_source(handle, route_params)
            await self._reply(
                update,
                f"已添加 X 账号 @{handle.removeprefix('@')}。\n"
                f"首次同步记录 {count} 条，后续只推送新帖。\n"
                f"当前可用 URL：{url}",
            )
        except Exception as exc:  # noqa: BLE001
            await self._reply(update, f"添加失败：{exc}")

    async def add_feed(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if len(context.args) < 2:
            await self._reply(update, "用法：/add_feed <name> <feed_url>")
            return
        name, feed_url = context.args[0], context.args[1]
        try:
            _, count, url = await self.service.add_custom_feed(name, feed_url)
            await self._reply(
                update,
                f"已添加 feed：{name}。\n首次同步记录 {count} 条，后续只推送新增内容。\nURL：{url}",
            )
        except Exception as exc:  # noqa: BLE001
            await self._reply(update, f"添加失败：{exc}")

    async def remove(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not context.args:
            await self._reply(update, "用法：/remove <name_or_handle>")
            return
        ok = self.service.remove_source(context.args[0])
        await self._reply(update, "已删除。" if ok else "未找到该 source。")

    async def list_sources(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._reply(update, self.service.list_sources_text())

    async def pause(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._set_enabled(update, context, enabled=False)

    async def resume(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._set_enabled(update, context, enabled=True)

    async def check(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not context.args:
            await self._reply(update, "用法：/check <name_or_handle>")
            return
        try:
            pushed = await self.service.check_source(context.args[0])
            await self._reply(update, f"检查完成，推送 {pushed} 条。")
        except Exception as exc:  # noqa: BLE001
            await self._reply(update, f"检查失败：{exc}")

    async def latest(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not context.args:
            await self._reply(update, "用法：/latest <x_handle>")
            return
        try:
            await self.service.push_latest(context.args[0])
            await self._reply(update, "已推送到频道。")
        except Exception as exc:  # noqa: BLE001
            await self._reply(update, f"失败：{exc}")

    async def status(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._reply(update, self.service.status_text())

    async def _set_enabled(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
        *,
        enabled: bool,
    ) -> None:
        if not context.args:
            command = "resume" if enabled else "pause"
            await self._reply(update, f"用法：/{command} <name_or_handle>")
            return
        ok = self.service.set_source_enabled(context.args[0], enabled)
        if ok:
            await self._reply(update, "已恢复。" if enabled else "已暂停。")
        else:
            await self._reply(update, "未找到该 source。")

    async def _reply(self, update: Update, text: str) -> None:
        if update.effective_message:
            await update.effective_message.reply_text(text)
