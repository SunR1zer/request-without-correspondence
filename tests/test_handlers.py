import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from bot.handlers import start, callback, text_answer
from bot.storage import Storage


class FakeMessage:
    counter = 0
    def __init__(self, text=''):
        FakeMessage.counter += 1
        self.message_id = FakeMessage.counter
        self.text = text
        self.responses = []
    async def reply_text(self, text, **kwargs):
        message = FakeMessage(text)
        self.responses.append(message)
        return message


class HandlerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.storage = Storage(Path(self.tmp.name) / 'test.db')
        self.storage.initialize()
        self.context = SimpleNamespace(user_data={}, bot_data={'storage': self.storage, 'recipient': None}, bot=SimpleNamespace(send_message=AsyncMock()))
        self.chat = SimpleNamespace(type='private', id=123)
        self.message = FakeMessage('/start')
        self.update = SimpleNamespace(effective_chat=self.chat, effective_message=self.message)
        await start(self.update, self.context)

    async def press(self, value):
        message = self.message.responses[-1]
        query = SimpleNamespace(data=value, message=message, answer=AsyncMock())
        update = SimpleNamespace(effective_chat=self.chat, effective_message=message, callback_query=query)
        await callback(update, self.context)
        self.message = message

    async def say(self, value):
        message = FakeMessage(value)
        update = SimpleNamespace(effective_chat=self.chat, effective_message=message)
        await text_answer(update, self.context)
        self.message = message

    async def test_flow_edit_and_save_without_recipient(self):
        await self.press('begin'); await self.press('type:site')
        await self.say('Сайт компании'); await self.say('Запись клиентов')
        await self.press('skip'); await self.press('skip'); await self.press('skip')
        await self.say('@customer')
        self.assertIn('@customer', self.message.responses[-1].text)
        await self.press('edit'); await self.press('field:0'); await self.say('Сайт школы')
        self.assertIn('Сайт школы', self.message.responses[-1].text)
        await self.press('confirm')
        self.assertIn('не настроена', self.message.responses[-1].text.lower())
        self.assertEqual(self.storage.get(1)['status'], 'not_configured')

    async def test_cancel_and_old_buttons_do_not_restart_form(self):
        await self.press('begin'); await self.press('type:bot')
        old_screen = self.message.responses[-1]
        await self.press('cancel')
        stale = SimpleNamespace(data='skip', message=old_screen, answer=AsyncMock())
        await callback(SimpleNamespace(effective_chat=self.chat, effective_message=old_screen, callback_query=stale), self.context)
        self.assertIsNone(self.context.user_data.get('form'))
        self.assertIn('отмен', self.message.responses[-1].text.lower())

    async def test_failed_send_retry_reports_success_only_after_delivery(self):
        self.context.bot_data['recipient'] = 99
        self.context.bot.send_message.side_effect = [OSError('offline'), None]
        await self.press('begin'); await self.press('type:automation')
        await self.say('Задача'); await self.say('Действие')
        await self.press('skip'); await self.press('skip'); await self.press('skip')
        await self.say('@customer'); await self.press('confirm')
        self.assertIn('не удалось', self.message.responses[-1].text.lower())
        self.assertEqual(self.storage.get(1)['status'], 'failed')
        await self.press('retry')
        self.assertEqual(self.storage.get(1)['status'], 'sent')
        self.assertIn('отправлена', self.message.responses[-1].text.lower())

    async def test_back_and_restart_change_the_form(self):
        await self.press('begin'); await self.press('type:other')
        await self.say('Первый ответ'); await self.say('Действие')
        await self.press('back'); await self.say('Новое действие')
        await self.press('skip'); await self.press('skip'); await self.press('skip')
        await self.say('email@example.com')
        self.assertIn('Новое действие', self.message.responses[-1].text)
        await self.press('restart'); await self.press('type:bot')
        self.assertEqual(self.context.user_data['form'].kind, 'bot')
        self.assertEqual(self.context.user_data['form'].answers, {})
        self.assertIsNone(self.storage.get(1))

    async def test_back_from_first_question_returns_to_types(self):
        await self.press('begin'); await self.press('type:site')
        await self.press('back')
        self.assertEqual(self.context.user_data['phase'], 'type')
        await self.press('type:bot')
        self.assertEqual(self.context.user_data['form'].kind, 'bot')
