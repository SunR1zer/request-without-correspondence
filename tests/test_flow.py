import asyncio
from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path

from bot.questions import QUESTIONS, TYPES
from bot.dialogue import Form
from bot.storage import Storage
from bot.delivery import deliver


class FormTests(unittest.TestCase):
    def test_all_types_have_specific_actions_question(self):
        prompts = []
        for kind in TYPES:
            form = Form(kind)
            prompts.append(form.current.prompt)
            self.assertTrue(form.current.required)
            form.answer('Описание')
            self.assertTrue(form.current.required)
            prompts.append(form.current.prompt)
        self.assertEqual(len(set(prompts[1::2])), 4)

    def test_skip_back_edit_and_validation(self):
        form = Form('site')
        with self.assertRaises(ValueError): form.answer('   ')
        with self.assertRaises(ValueError): form.skip()
        form.answer('Для людей')
        form.answer('Записывать')
        form.skip()
        self.assertEqual(form.answers['materials'], '')
        form.back()
        form.answer('Есть примеры')
        form.skip()
        form.skip()
        form.answer('@client')
        self.assertTrue(form.complete)
        form.edit(0)
        form.answer('Для компании')
        self.assertTrue(form.complete)
        self.assertIn('Для компании', form.summary())
        self.assertIn('@client', form.summary())
        self.assertIn('Есть примеры', form.summary())
        with self.assertRaises(ValueError):
            form.edit(99)

    def test_answer_length_limited(self):
        form = Form('bot')
        with self.assertRaises(ValueError): form.answer('x' * 251)


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.storage = Storage(Path(self.directory.name) / 'db.sqlite3')
        self.storage.initialize()
        self.form = Form('other')
        self.form.answer('Проект')
        self.form.answer('Действие')
        self.form.skip(); self.form.skip(); self.form.skip(); self.form.answer('@contact')

    def tearDown(self): self.directory.cleanup()

    def test_saved_without_recipient(self):
        async def run():
            result = await deliver(self.storage, self.form, None, None, None)
            self.assertEqual(result.status, 'not_configured')
            self.assertEqual(self.storage.get(result.id)['status'], 'not_configured')
        asyncio.run(run())

    def test_failure_then_retry_updates_same_record(self):
        async def run():
            async def fail(chat_id, text): raise OSError('network')
            first = await deliver(self.storage, self.form, 123, fail, None)
            self.assertEqual(first.status, 'failed')
            messages = []
            async def succeed(chat_id, text): messages.append((chat_id, text))
            second = await deliver(self.storage, self.form, 123, succeed, first.id)
            self.assertEqual(second.id, first.id)
            self.assertEqual(second.status, 'sent')
            self.assertEqual(messages[0][0], 123)
            self.assertIn('@contact', messages[0][1])
            self.assertEqual(self.storage.get(first.id)['status'], 'sent')
            with closing(sqlite3.connect(self.storage.path)) as db:
                self.assertEqual(db.execute('select count(*) from requests').fetchone()[0], 1)
        asyncio.run(run())
