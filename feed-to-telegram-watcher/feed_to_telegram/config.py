from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


def _project_dir() -> Path:
    return Path(__file__).resolve().parents[1]


def _expand_project_dir(value: str) -> str:
    return value.replace("${PROJECT_DIR}", str(_project_dir()))


def _split_csv(value: str) -> list[str]:
    return [part.strip().rstrip("/") for part in value.split(",") if part.strip()]


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str
    telegram_default_channel: str | None
    rsshub_base_urls: list[str]
    poll_interval_seconds: int
    request_timeout_seconds: int
    source_request_gap_seconds: float
    max_message_length: int
    database_path: Path
    log_level: str
    telegraph_token: str | None


def load_settings() -> Settings:
    load_dotenv()

    database_url = _expand_project_dir(
        os.getenv("DATABASE_URL", "sqlite:///${PROJECT_DIR}/data/bot.db")
    )
    if not database_url.startswith("sqlite:///"):
        raise ValueError("Only sqlite:/// DATABASE_URL is supported in v0.1")

    rsshub_base_urls = _split_csv(os.getenv("RSSHUB_BASE_URLS", "https://rsshub.app"))
    if not rsshub_base_urls:
        raise ValueError("RSSHUB_BASE_URLS must contain at least one URL")

    return Settings(
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_default_channel=os.getenv("TELEGRAM_DEFAULT_CHANNEL") or None,
        rsshub_base_urls=rsshub_base_urls,
        poll_interval_seconds=int(os.getenv("POLL_INTERVAL_SECONDS", "300")),
        request_timeout_seconds=int(os.getenv("REQUEST_TIMEOUT_SECONDS", "20")),
        source_request_gap_seconds=float(os.getenv("SOURCE_REQUEST_GAP_SECONDS", "2")),
        max_message_length=int(os.getenv("MAX_MESSAGE_LENGTH", "3500")),
        database_path=Path(database_url.removeprefix("sqlite:///")),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        telegraph_token=os.getenv("TELEGRAPH_TOKEN") or None,
    )

