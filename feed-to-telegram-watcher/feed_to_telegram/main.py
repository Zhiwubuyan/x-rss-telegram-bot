from __future__ import annotations

import argparse
import asyncio
import logging

from telegram.ext import Application

from .bot import TelegramBotApp
from .config import load_settings
from .db import Database
from .publisher import TelegramPublisher
from .service import WatcherService
from .telegraph import TelegraphClient


async def scheduler_loop(service: WatcherService) -> None:
    while True:
        try:
            await service.check_all_sources()
        except Exception:
            logging.exception("scheduled check failed")
        await asyncio.sleep(service.settings.poll_interval_seconds)


async def run_bot() -> None:
    settings = load_settings()
    logging.basicConfig(level=getattr(logging, settings.log_level, logging.INFO))
    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is required")

    db = Database(settings.database_path)
    telegraph = TelegraphClient(settings.telegraph_token)
    token = await telegraph.ensure_account()
    if not settings.telegraph_token:
        logging.info("Telegraph token not configured, auto-created. Add to .env: TELEGRAPH_TOKEN=%s", token)

    publisher = TelegramPublisher(
        settings.telegram_bot_token, settings.max_message_length, telegraph
    )
    service = WatcherService(settings, db, publisher)
    bot_app = TelegramBotApp(settings.telegram_bot_token, service).build()

    async with bot_app:
        await bot_app.start()
        await bot_app.updater.start_polling()
        scheduler = asyncio.create_task(scheduler_loop(service))
        try:
            await asyncio.Event().wait()
        finally:
            scheduler.cancel()
            await _cancel_task(scheduler)
            await bot_app.updater.stop()
            await bot_app.stop()


async def run_once(source: str | None) -> None:
    settings = load_settings()
    logging.basicConfig(level=getattr(logging, settings.log_level, logging.INFO))
    publisher = (
        TelegramPublisher(settings.telegram_bot_token, settings.max_message_length)
        if settings.telegram_bot_token
        else None
    )
    service = WatcherService(settings, Database(settings.database_path), publisher)
    if source:
        pushed = await service.check_source(source)
        print(f"pushed={pushed}")
    else:
        pushed, failed = await service.check_all_sources()
        print(f"pushed={pushed} failed_sources={failed}")


async def _cancel_task(task: asyncio.Task) -> None:
    try:
        await task
    except asyncio.CancelledError:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Feed-to-Telegram Watcher")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("bot", help="Run Telegram bot and scheduler")
    run_once_parser = subparsers.add_parser("run-once", help="Run one feed check")
    run_once_parser.add_argument("--source", help="Optional source name")

    args = parser.parse_args()
    if args.command == "run-once":
        asyncio.run(run_once(args.source))
    else:
        asyncio.run(run_bot())


if __name__ == "__main__":
    main()

