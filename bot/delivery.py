"""Сначала сохраняем заявку, затем отдельно отмечаем результат доставки."""
import logging
from dataclasses import dataclass

from telegram.error import TelegramError

logger = logging.getLogger(__name__)


@dataclass
class DeliveryResult:
    id: int
    status: str


async def deliver(storage, form, recipient, send, request_id):
    if request_id is None:
        request_id = storage.save(form)
    if recipient is None:
        status = 'not_configured'
    else:
        try:
            await send(recipient, f'Новая заявка №{request_id}\n\n{form.summary()}')
        except (TelegramError, OSError):
            # Не пишем текст исключения в лог: в нём могут оказаться контакты.
            logger.warning('Не удалось доставить заявку №%s', request_id)
            status = 'failed'
        else:
            status = 'sent'
    storage.set_status(request_id, status)
    return DeliveryResult(request_id, status)
