"""Read and validate settings from environment variables."""
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


class ConfigError(ValueError):
    """An invalid setting that is safe to show to the user."""


@dataclass(frozen=True)
class Config:
    token: str
    recipient: int | None
    database_path: Path


def load_config(env: Mapping[str, str]) -> Config:
    token = env.get('BOT_TOKEN', '').strip()
    if not token:
        raise ConfigError('Set BOT_TOKEN in .env or in the environment.')
    value = env.get('RECIPIENT_CHAT_ID', '').strip()
    try:
        recipient = int(value) if value else None
    except ValueError as exc:
        raise ConfigError('RECIPIENT_CHAT_ID must be a number or empty.') from exc
    path = env.get('DATABASE_PATH', '').strip() or 'data/requests.sqlite3'
    return Config(token, recipient, Path(path))
