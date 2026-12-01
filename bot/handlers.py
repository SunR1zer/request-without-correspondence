"""Telegram interface: buttons and form actions."""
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
    """Show a screen again if delivery failed."""
    if update.effective_chat.type != 'private':
        return
    data = context.user_data
    pending = data.get('pending_screen')
    if pending:
        text, rows = pending
        await show(update, context, text, rows, prefix='Screen restored. If you sent an answer after the error, please send it again.\n\n')
    elif data.get('phase') == 'delivery_unknown':
        await show(update, context, f"Request #{data['request_id']} was saved, but delivery status is unknown. Please contact the developer another way.", [[('Close', 'cancel')]])
    elif data.get('last_screen'):
        text, rows = data['last_screen']
        await show(update, context, text, rows)
    else:
        await update.effective_message.reply_text('There is no screen to restore. Send /start to begin.')


async def start(update, context):
    if update.effective_chat.type != 'private':
        await update.effective_message.reply_text('Please open a private chat with the bot.')
        return
    context.user_data.clear()
    context.user_data['phase'] = 'welcome'
    await show(update, context, 'Hi! I will help you prepare a development brief. It takes a few minutes. After confirmation your answers and contact details are saved by the bot owner and may be sent to them.', [[('Start', 'begin')]])


async def my_id(update, context):
    if update.effective_chat.type == 'private':
        await update.effective_message.reply_text(f'This private chat ID: {update.effective_chat.id}')


async def cancel(update, context):
    if update.effective_chat.type != 'private':
        return
    saved = context.user_data.get('request_id') is not None
    context.user_data.clear()
    suffix = ' The saved request remains in the database.' if saved else ''
    await update.effective_message.reply_text('Form cancelled.' + suffix + ' Send /start to begin again.')


async def choose_type(update, context):
    context.user_data['phase'] = 'type'
    await show(update, context, 'What kind of project do you have?', [[(name, 'type:' + key)] for key, name in TYPES.items()] + [[('Cancel', 'cancel')]])


async def question(update, context):
    form = context.user_data['form']
    context.user_data['phase'] = 'question'
    q = form.current
    rows = []
    if not q.required:
        rows.append([('Skip', 'skip')])
    rows.append([('Back', 'back')])
    rows.append([('Cancel', 'cancel')])
    optional = ' Optional.' if not q.required else ' Required.'
    await show(update, context, f'Question {form.index + 1} of {len(form.questions)}\n\n{q.prompt}{optional}\nReply with text (up to 250 characters).', rows)


async def review(update, context):
    context.user_data['phase'] = 'review'
    form = context.user_data['form']
    await show(update, context, 'Review your request:\n\n' + form.summary(), [
        [('Submit request', 'confirm')], [('Edit an answer', 'edit')],
        [('Start over', 'restart'), ('Cancel', 'cancel')],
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
        await update.effective_message.reply_text('Use the buttons or send /start to begin.')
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
        logger.error('Database error')
        data['phase'] = 'storage_error'
        request_id = data.get('request_id')
        if request_id is None:
            message = 'Database error. Could not confirm that the request was saved; please contact the developer another way.'
        else:
            message = f'Request #{request_id} was saved, but delivery status is unknown due to a database error. Please contact the developer another way.'
        await show(update, context, message, [[('Close', 'cancel')]])
        return
    if result.status == 'failed':
        data['phase'] = 'retry'
        await show(update, context, f'Request #{result.id} was saved, but delivery could not be confirmed. The message may have arrived despite a network error; retrying could create a duplicate.', [[('Try again', 'retry')], [('Close', 'cancel')]])
    else:
        data['phase'] = 'done'
        if result.status == 'sent':
            text = f'Thank you! Request #{result.id} was saved and sent to the developer.'
        else:
            text = f'Request #{result.id} was saved, but delivery is not configured. This is demo mode: the developer has not received it.'
        await show(update, context, text, [[('New request', 'restart')]])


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
        return  # This button belongs to an old screen.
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
        rows.append([('Back to request', 'review')])
        await show(update, context, 'Which answer would you like to edit?', rows)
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
        await update.effective_message.reply_text('Please send a text answer. You may include links to files.')


async def error_handler(update, context):
    error = context.error
    if isinstance(error, Conflict):
        category = 'Conflict: multiple bot instances may be running'
    elif isinstance(error, (NetworkError, OSError)):
        category = 'Telegram connection error'
    elif isinstance(error, TelegramError):
        category = 'Telegram error'
    elif isinstance(error, sqlite3.Error):
        category = 'Database error'
    else:
        category = 'Application error'
    # Do not log exception text, which may contain a token or contacts.
    logger.error('%s (%s)', category, type(error).__name__)
    if update and update.effective_message:
        try:
            data = context.user_data or {}
            if data.get('pending_screen'):
                message = 'Could not show the next screen. Send /resume to restore it.'
            elif data.get('phase') == 'delivery_unknown' and data.get('request_id'):
                message = f"Request #{data['request_id']} was saved, but delivery status is unknown. Send /resume."
            else:
                message = 'An error occurred. Send /resume to restore the screen or /start for a new form.'
            await update.effective_message.reply_text(message)
        except (TelegramError, OSError):
            pass
