import unittest
from pathlib import Path
from bot.config import load_config


class ConfigTests(unittest.TestCase):
    def test_token_required_and_recipient_integer(self):
        with self.assertRaisesRegex(ValueError, 'BOT_TOKEN'):
            load_config({})
        with self.assertRaisesRegex(ValueError, 'RECIPIENT_CHAT_ID'):
            load_config({'BOT_TOKEN': 'token', 'RECIPIENT_CHAT_ID': 'abc'})
        config = load_config({'BOT_TOKEN': 'token', 'RECIPIENT_CHAT_ID': '-100123', 'DATABASE_PATH': 'data/test.sqlite3'})
        self.assertEqual(config.recipient, -100123)
        self.assertEqual(config.database_path, Path('data/test.sqlite3'))
