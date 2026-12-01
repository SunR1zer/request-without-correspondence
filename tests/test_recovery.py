import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from types import SimpleNamespace
from unittest.mock import AsyncMock

from telegram import Update, User
from telegram.error import NetworkError
from telegram.ext import Application

from bot import handlers
from bot.__main__ import register_handlers
from bot.dialogue import Form
from bot.storage import Storage


class Message:
    counter = 0
    def __init__(self, text=''):
        Message.counter += 1
        self.message_id = Message.counter
        self.text = text
        self.sent = []
        self.fail_next = False
        self.reply_markup = None
    async def reply_text(self, text, **kwargs):
        if self.fail_next:
            self.fail_next = False
            raise NetworkError('temporary network issue')
        message = Message(text)
        message.reply_markup = kwargs.get('reply_markup')
        self.sent.append(message)
        return message


class RecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.storage = Storage(Path(self.tmp.name) / 'db.sqlite3')
        self.storage.initialize()
        self.chat = SimpleNamespace(type='private', id=123)
        self.context = SimpleNamespace(user_data={'phase': 'question', 'form': Form('site')}, bot_data={'storage': self.storage, 'recipient': 123}, bot=SimpleNamespace(send_message=AsyncMock()))

    def update(self, message):
        return SimpleNamespace(effective_chat=self.chat, effective_message=message)

    async def test_failed_next_question_is_resent_before_accepting_another_answer(self):
        original = Message('Первый ответ')
        original.fail_next = True
        with self.assertRaises(NetworkError):
            await handlers.text_answer(self.update(original), self.context)
        retry = Message('Это не ответ на следующий вопрос')
        await handlers.text_answer(self.update(retry), self.context)
        self.assertIn('Вопрос 2', retry.sent[-1].text)
        self.assertNotIn('actions', self.context.user_data['form'].answers)
        self.assertEqual(self.context.user_data['form'].answers['description'], 'Первый ответ')

    async def test_resume_repeats_last_successful_screen(self):
        message = Message()
        await handlers.question(self.update(message), self.context)
        recovery = Message('/resume')
        await handlers.resume(self.update(recovery), self.context)
        self.assertIn('Вопрос 1', recovery.sent[-1].text)
        self.assertEqual(self.context.user_data['form'].answers, {})

    async def test_old_button_after_display_failure_only_recovers_current_question(self):
        previous = Message('Старый экран')
        self.context.user_data['screen'] = previous.message_id
        answer = Message('Первый ответ')
        answer.fail_next = True
        with self.assertRaises(NetworkError):
            await handlers.text_answer(self.update(answer), self.context)
        query = SimpleNamespace(data='back', message=previous, answer=AsyncMock())
        update = SimpleNamespace(effective_chat=self.chat, effective_message=previous, callback_query=query)
        await handlers.callback(update, self.context)
        self.assertIn('Вопрос 2', previous.sent[-1].text)
        self.assertEqual(self.context.user_data['form'].index, 1)
        self.assertEqual(self.context.user_data['form'].answers['description'], 'Первый ответ')

    async def test_unknown_delivery_warning_close_button_keeps_one_saved_request(self):
        form = self.context.user_data['form']
        form.answer('Сайт'); form.answer('Заявки')
        form.skip(); form.skip(); form.skip(); form.answer('@test')
        self.context.user_data['phase'] = 'review'
        self.context.bot.send_message.side_effect = RuntimeError('program error')
        original = Message()
        with self.assertRaises(RuntimeError):
            await handlers.submit(self.update(original), self.context)
        self.assertEqual(self.context.user_data['request_id'], 1)
        self.context.error = RuntimeError('program error')
        await handlers.error_handler(self.update(original), self.context)
        self.assertIn('№1', original.sent[-1].text)
        recovery = Message('/resume')
        await handlers.resume(self.update(recovery), self.context)
        screen = recovery.sent[-1]
        button = screen.reply_markup.inline_keyboard[0][0]
        self.assertEqual(button.callback_data, 'cancel')
        query = SimpleNamespace(data=button.callback_data, message=screen, answer=AsyncMock())
        update = SimpleNamespace(effective_chat=self.chat, effective_message=screen, callback_query=query)
        await handlers.callback(update, self.context)
        self.assertEqual(self.context.user_data, {})
        self.assertIn('остаётся в базе', screen.sent[-1].text)
        self.assertEqual(self.context.bot.send_message.await_count, 1)
        with closing(sqlite3.connect(self.storage.path)) as db:
            self.assertEqual(db.execute('select count(*) from requests').fetchone()[0], 1)
            self.assertEqual(db.execute('select status from requests').fetchone()[0], 'pending')

    async def test_stale_cancel_does_not_close_unknown_delivery_warning(self):
        self.context.user_data.update(phase='delivery_unknown', request_id=1)
        recovery = Message('/resume')
        await handlers.resume(self.update(recovery), self.context)
        stale = Message('старый экран')
        query = SimpleNamespace(data='cancel', message=stale, answer=AsyncMock())
        update = SimpleNamespace(effective_chat=self.chat, effective_message=stale, callback_query=query)
        await handlers.callback(update, self.context)
        self.assertEqual(self.context.user_data['phase'], 'delivery_unknown')
        self.assertEqual(stale.sent, [])

    async def test_repeated_failed_resume_does_not_accumulate_explanation(self):
        first = Message('Ответ')
        first.fail_next = True
        with self.assertRaises(NetworkError):
            await handlers.text_answer(self.update(first), self.context)
        original, _ = self.context.user_data['pending_screen']
        for _ in range(3):
            recovery = Message('/resume')
            recovery.fail_next = True
            with self.assertRaises(NetworkError):
                await handlers.resume(self.update(recovery), self.context)
            self.assertEqual(self.context.user_data['pending_screen'][0], original)
        recovery = Message('/resume')
        await handlers.resume(self.update(recovery), self.context)
        self.assertEqual(recovery.sent[-1].text.count('Восстановленный экран.'), 1)
        self.assertIn('Вопрос 2', recovery.sent[-1].text)
        self.assertEqual(self.context.user_data['last_screen'][0], original)

    async def test_callback_acknowledgement_failure_then_resume_restores_question(self):
        message = Message()
        await handlers.question(self.update(message), self.context)
        screen = message.sent[-1]
        query = SimpleNamespace(data='back', message=screen, answer=AsyncMock(side_effect=NetworkError('offline')))
        update = SimpleNamespace(effective_chat=self.chat, effective_message=screen, callback_query=query)
        with self.assertRaises(NetworkError):
            await handlers.callback(update, self.context)
        recovery = Message('/resume')
        await handlers.resume(self.update(recovery), self.context)
        self.assertIn('Вопрос 1', recovery.sent[-1].text)
        self.assertEqual(self.context.user_data['form'].answers, {})

    async def test_database_status_failure_keeps_saved_id_and_warns_delivery_unknown(self):
        form = self.context.user_data['form']
        form.answer('Сайт'); form.answer('Заявки')
        form.skip(); form.skip(); form.skip(); form.answer('@test')
        self.context.user_data['phase'] = 'review'
        self.storage.set_status = lambda *args: (_ for _ in ()).throw(sqlite3.OperationalError('disk error'))
        message = Message()
        await handlers.submit(self.update(message), self.context)
        self.assertEqual(self.context.user_data.get('request_id'), 1)
        self.assertIsNotNone(self.storage.get(1))
        self.assertIn('№1', message.sent[-1].text)
        self.assertIn('неизвест', message.sent[-1].text.lower())
        self.assertNotIn('попробовать снова', str(message.sent[-1].text).lower())

    async def test_confirmation_screen_failure_recovers_without_resending_or_duplicate_row(self):
        form = self.context.user_data['form']
        form.answer('Сайт'); form.answer('Заявки')
        form.skip(); form.skip(); form.skip(); form.answer('@test')
        self.context.user_data['phase'] = 'review'
        message = Message()
        message.fail_next = True
        with self.assertRaises(NetworkError):
            await handlers.submit(self.update(message), self.context)
        self.assertEqual(self.storage.get(1)['status'], 'sent')
        self.assertEqual(self.context.user_data['request_id'], 1)
        recovery = Message('/resume')
        await handlers.resume(self.update(recovery), self.context)
        self.assertIn('отправлена', recovery.sent[-1].text)
        self.assertEqual(self.context.bot.send_message.await_count, 1)
        with closing(sqlite3.connect(self.storage.path)) as db:
            self.assertEqual(db.execute('select count(*) from requests').fetchone()[0], 1)

    async def test_programming_error_is_not_reported_as_network_delivery_failure(self):
        from bot.delivery import deliver
        form = self.context.user_data['form']
        form.answer('Сайт'); form.answer('Заявки')
        form.skip(); form.skip(); form.skip(); form.answer('@test')
        async def broken(*args): raise RuntimeError('bug')
        with self.assertRaises(RuntimeError):
            await deliver(self.storage, form, 123, broken, None)


class EditedMessagesTests(unittest.TestCase):
    def test_edited_messages_and_commands_are_not_routed(self):
        app = Application.builder().token('123456:TESTTOKEN').build()
        register_handlers(app)
        object.__setattr__(app.bot, '_bot_user', User(id=123456, is_bot=True, first_name='Test', username='test_bot'))
        base = {'message_id': 5, 'date': 1700000000, 'chat': {'id': 7, 'type': 'private'}, 'from': {'id': 7, 'is_bot': False, 'first_name': 'Test'}}
        for text, entities in [('исправленный текст', []), ('/start', [{'type': 'bot_command', 'offset': 0, 'length': 6}])]:
            update = Update.de_json({'update_id': 1, 'edited_message': {**base, 'text': text, 'entities': entities}}, app.bot)
            self.assertFalse(any(handler.check_update(update) for group in app.handlers.values() for handler in group))
        normal = Update.de_json({'update_id': 2, 'message': {**base, 'text': 'новый ответ'}}, app.bot)
        self.assertTrue(any(handler.check_update(normal) for group in app.handlers.values() for handler in group))
