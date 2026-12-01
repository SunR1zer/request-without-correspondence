"""Telegram-интерфейс: кнопки и перевод сообщений в действия анкеты."""
import logging
import sqlite3
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import Conflict, NetworkError, TelegramError

from bot.delivery import deliver
from bot.dialogue import Form
from bot.questions import TYPES

logger = logging.getLogger(__name__)


def keyboard(rows):
    return InlineKeyboardMarkup([[InlineKeyboardButton(label, callback_data=data) for label, data in row] for row in rows])


async def show(update, context, text, rows, *, prefix=""):
    data = context.user_data
    data['screen'] = None
    data['pending_screen'] = (text, rows)
    message = await update.effective_message.reply_text(prefix + text, reply_markup=keyboard(rows))
    data['screen'] = message.message_id
    data['last_screen'] = (text, rows)
    data.pop('pending_screen', None)


async def resume(update, context):
    """Повторно показать экран, который не удалось доставить."""
    if update.effective_chat.type != 'private':
        return
    data = context.user_data
    pending = data.get('pending_screen')
    if pending:
        text, rows = pending
        await show(update, context, text, rows, prefix='Восстановленный экран. Если вы отправили ответ после сбоя, отправьте его ещё раз.\n\n')
    elif data.get('phase') == 'delivery_unknown':
        await show(update, context, f"Заявка №{data['request_id']} сохранена, но статус доставки неизвестен. Свяжитесь с исполнителем другим способом.", [[('Закрыть', 'cancel')]])
    elif data.get('last_screen'):
        text, rows = data['last_screen']
        await show(update, context, text, rows)
    else:
        await update.effective_message.reply_text('Нет экрана для восстановления. Отправьте /start, чтобы начать анкету.')


async def start(update, context):
    if update.effective_chat.type != 'private':
        await update.effective_message.reply_text('Пожалуйста, откройте личный чат с ботом.')
        return
    context.user_data.clear()
    context.user_data['phase'] = 'welcome'
    await show(update, context, 'Привет! Помогу составить понятную заявку на разработку. Это займёт несколько минут. После подтверждения ответы и контакт сохранятся у владельца бота и могут быть отправлены ему.', [[('Начать', 'begin')]])


async def my_id(update, context):
    if update.effective_chat.type == 'private':
        await update.effective_message.reply_text(f'ID этого личного чата: {update.effective_chat.id}')


async def cancel(update, context):
    if update.effective_chat.type != 'private':
        return
    saved = context.user_data.get('request_id') is not None
    context.user_data.clear()
    suffix = ' Сохранённая заявка остаётся в базе.' if saved else ''
    await update.effective_message.reply_text('Заполнение отменено.' + suffix + ' Чтобы начать снова, отправьте /start.')


async def choose_type(update, context):
    context.user_data['phase'] = 'type'
    await show(update, context, 'Какую задачу вы хотите решить?', [[(name, 'type:' + key)] for key, name in TYPES.items()] + [[('Отменить', 'cancel')]])


async def question(update, context):
    form = context.user_data['form']
    context.user_data['phase'] = 'question'
    q = form.current
    rows = []
    if not q.required:
        rows.append([('Пропустить', 'skip')])
    rows.append([('Назад', 'back')])
    rows.append([('Отменить', 'cancel')])
    optional = ' Можно пропустить.' if not q.required else ' Обязательный ответ.'
    await show(update, context, f'Вопрос {form.index + 1} из {len(form.questions)}\n\n{q.prompt}{optional}\nОтветьте текстом (до 250 символов).', rows)


async def review(update, context):
    context.user_data['phase'] = 'review'
    form = context.user_data['form']
    await show(update, context, 'Проверьте заявку:\n\n' + form.summary(), [
        [('Отправить заявку', 'confirm')], [('Изменить ответ', 'edit')],
        [('Начать заново', 'restart'), ('Отменить', 'cancel')],
    ])


async def after_answer(update, context):
    if context.user_data['form'].complete:
        await review(update, context)
    else:
        await question(update, context)


async def text_answer(update, context):
    if update.effective_chat.type != 'private':
        return
    if context.user_data.get('pending_screen') or context.user_data.get('phase') == 'delivery_unknown':
        await resume(update, context)
        return
    if context.user_data.get('phase') != 'question':
        await update.effective_message.reply_text('Используйте кнопки или отправьте /start, чтобы начать.')
        return
    try:
        context.user_data['form'].answer(update.effective_message.text)
    except ValueError as exc:
        await update.effective_message.reply_text(str(exc))
        return
    await after_answer(update, context)


async def submit(update, context):
    data = context.user_data
    storage = context.bot_data['storage']
    recipient = context.bot_data['recipient']

    async def send(chat_id, text):
        await context.bot.send_message(chat_id=chat_id, text=text)

    try:
        if data.get('request_id') is None:
            data['request_id'] = storage.save(data['form'])
        data['phase'] = 'delivery_unknown'
        result = await deliver(storage, data['form'], recipient, send, data['request_id'])
    except sqlite3.Error:
        logger.error('Ошибка работы с базой данных')
        data['phase'] = 'storage_error'
        request_id = data.get('request_id')
        if request_id is None:
            message = 'Ошибка базы данных. Не удалось подтвердить сохранение заявки; свяжитесь с исполнителем другим способом.'
        else:
            message = f'Заявка №{request_id} сохранена, но статус доставки неизвестен из-за ошибки базы данных. Свяжитесь с исполнителем другим способом.'
        await show(update, context, message, [[('Закрыть', 'cancel')]])
        return
    if result.status == 'failed':
        data['phase'] = 'retry'
        await show(update, context, f'Заявка №{result.id} сохранена, но подтвердить отправку исполнителю не удалось. При сбое сети сообщение могло дойти; повторная попытка может создать дубль.', [[('Попробовать снова', 'retry')], [('Закрыть', 'cancel')]])
    else:
        data['phase'] = 'done'
        if result.status == 'sent':
            text = f'Спасибо! Заявка №{result.id} сохранена и отправлена исполнителю.'
        else:
            text = f'Заявка №{result.id} сохранена, но отправка исполнителю не настроена. Это тестовый режим: исполнитель её не получил.'
        await show(update, context, text, [[('Новая заявка', 'restart')]])


async def callback(update, context):
    query = update.callback_query
    await query.answer()
    if update.effective_chat.type != 'private':
        return
    data = context.user_data
    if data.get('pending_screen'):
        await resume(update, context)
        return
    if query.message.message_id != data.get('screen'):
        return  # Кнопка относится к старому экрану.
    action = query.data
    phase = data.get('phase')
    if action == 'cancel':
        await cancel(update, context)
    elif phase == 'delivery_unknown':
        await resume(update, context)
    elif action == 'restart' and phase in ('review', 'done'):
        data.clear()
        await choose_type(update, context)
    elif action == 'begin' and phase == 'welcome':
        await choose_type(update, context)
    elif action.startswith('type:') and phase == 'type' and action[5:] in TYPES:
        data['form'] = Form(action[5:])
        await question(update, context)
    elif action == 'skip' and phase == 'question' and not data['form'].current.required:
        data['form'].skip()
        await after_answer(update, context)
    elif action == 'back' and phase == 'question':
        if data['form'].index == 0 and not data['form'].editing:
            data.pop('form')
            await choose_type(update, context)
        else:
            data['form'].back()
            await after_answer(update, context)
    elif action == 'edit' and phase == 'review':
        data['phase'] = 'edit'
        rows = [[(q.title, f'field:{i}')] for i, q in enumerate(data['form'].questions)]
        rows.append([('Назад к заявке', 'review')])
        await show(update, context, 'Какой ответ изменить?', rows)
    elif action.startswith('field:') and phase == 'edit':
        try:
            data['form'].edit(int(action[6:]))
        except ValueError:
            return
        await question(update, context)
    elif action == 'review' and phase == 'edit':
        await review(update, context)
    elif (action == 'confirm' and phase == 'review') or (action == 'retry' and phase == 'retry'):
        await submit(update, context)


async def unsupported(update, context):
    if update.effective_chat.type == 'private':
        await update.effective_message.reply_text('Пожалуйста, отправьте ответ текстом. Ссылки на файлы можно вставить в сообщение.')


async def error_handler(update, context):
    error = context.error
    if isinstance(error, Conflict):
        category = 'Конфликт: возможно, запущено несколько копий бота'
    elif isinstance(error, (NetworkError, OSError)):
        category = 'Ошибка соединения с Telegram'
    elif isinstance(error, TelegramError):
        category = 'Ошибка Telegram'
    elif isinstance(error, sqlite3.Error):
        category = 'Ошибка базы данных'
    else:
        category = 'Ошибка программы'
    # Текст исключения может содержать токен или контакты, поэтому не записываем его.
    logger.error('%s (%s)', category, type(error).__name__)
    if update and update.effective_message:
        try:
            data = context.user_data or {}
            if data.get('pending_screen'):
                message = 'Не удалось показать следующий экран. Отправьте /resume, чтобы восстановить его.'
            elif data.get('phase') == 'delivery_unknown' and data.get('request_id'):
                message = f"Заявка №{data['request_id']} сохранена, но статус доставки неизвестен. Отправьте /resume."
            else:
                message = 'Произошла ошибка. Отправьте /resume для восстановления или /start для новой анкеты.'
            await update.effective_message.reply_text(message)
        except (TelegramError, OSError):
            pass
