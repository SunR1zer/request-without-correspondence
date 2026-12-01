import unittest

from bot.questions import TYPES, questions_for


class EnglishInterfaceTests(unittest.TestCase):
    def test_project_types_and_questions_are_in_english(self):
        self.assertIn('Website', TYPES['site'])
        self.assertIn('What', questions_for('site')[0].prompt)
