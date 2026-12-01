"""Save the request first, then record the delivery result."""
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
            await send(recipient, f'New request #{request_id}\n\n{form.summary()}')
        except (TelegramError, OSError):
            # Do not log exception text, which may contain contact details.
            logger.warning('Could not deliver request #%s', request_id)
            status = 'failed'
        else:
            status = 'sent'
    storage.set_status(request_id, status)
    return DeliveryResult(request_id, status)
