import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from bot import __main__ as startup


class StartupTests(unittest.TestCase):
    def run_start(self, env, **patches):
        output = io.StringIO()
        with patch.object(startup, 'load_dotenv'), patch.dict(os.environ, env, clear=True), redirect_stderr(output):
            if 'storage_error' in patches:
                with patch.object(startup.Storage, 'initialize', side_effect=patches['storage_error']):
                    result = startup.safe_main()
            else:
                result = startup.safe_main()
        return result, output.getvalue()

    def test_invalid_settings_are_reported_as_settings_error(self):
        result, output = self.run_start({})
        self.assertEqual(result, 1)
        self.assertIn('BOT_TOKEN', output)
        self.assertNotIn('database', output.lower())

    def test_real_sqlite_open_error_is_reported_as_database_error(self):
        with tempfile.TemporaryDirectory() as directory:
            result, output = self.run_start({'BOT_TOKEN': 'test-token', 'DATABASE_PATH': str(Path(directory))})
        self.assertEqual(result, 1)
        self.assertIn('database', output.lower())
        self.assertNotIn('test-token', output)

    def test_unexpected_error_identified_without_exception_text(self):
        secret = 'example-secret-never-print'
        result, output = self.run_start({'BOT_TOKEN': 'test-token'}, storage_error=RuntimeError(secret))
        self.assertEqual(result, 1)
        self.assertIn('RuntimeError', output)
        self.assertIn('Unexpected', output)
        self.assertNotIn('database', output.lower())
        self.assertNotIn(secret, output)
        self.assertNotIn('test-token', output)

    def test_unexpected_value_error_during_storage_is_not_a_settings_error(self):
        secret = 'private-value-never-print'
        result, output = self.run_start({'BOT_TOKEN': 'test-token'}, storage_error=ValueError(secret))
        self.assertEqual(result, 1)
        self.assertIn('Unexpected', output)
        self.assertIn('ValueError', output)
        self.assertNotIn('Configuration error', output)
        self.assertNotIn(secret, output)
