"""Чтение и проверка настроек из переменных окружения."""
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


class ConfigError(ValueError):
    """Некорректная настройка, которую можно показать пользователю."""


@dataclass(frozen=True)
class Config:
    token: str
    recipient: int | None
    database_path: Path


def load_config(env: Mapping[str, str]) -> Config:
    token = env.get('BOT_TOKEN', '').strip()
    if not token:
        raise ConfigError('Укажите BOT_TOKEN в файле .env или в переменных окружения.')
    value = env.get('RECIPIENT_CHAT_ID', '').strip()
    try:
        recipient = int(value) if value else None
    except ValueError as exc:
        raise ConfigError('RECIPIENT_CHAT_ID должен быть числом или оставаться пустым.') from exc
    path = env.get('DATABASE_PATH', '').strip() or 'data/requests.sqlite3'
    return Config(token, recipient, Path(path))
