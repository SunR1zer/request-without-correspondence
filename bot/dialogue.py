"""State of a form, independent of Telegram."""
from bot.questions import QUESTIONS, TYPES


class Form:
    def __init__(self, kind: str):
        if kind not in TYPES:
            raise ValueError('Unknown project type')
        self.kind = kind
        self.questions = QUESTIONS[kind]
        self.answers: dict[str, str] = {}
        self.index = 0
        self.editing = False

    @property
    def current(self):
        return self.questions[self.index]

    @property
    def complete(self):
        return self.index == len(self.questions)

    def answer(self, value: str):
        value = value.strip()
        if not value or len(value) > 250:
            raise ValueError('Enter between 1 and 250 characters.')
        self.answers[self.current.key] = value
        self._advance()

    def skip(self):
        if self.current.required:
            raise ValueError('This question requires an answer.')
        self.answers[self.current.key] = ''
        self._advance()

    def _advance(self):
        if self.editing:
            self.editing = False
            self.index = len(self.questions)
        else:
            self.index += 1

    def back(self):
        if self.editing:
            self.editing = False
            self.index = len(self.questions)
        elif self.index > 0:
            self.index -= 1

    def edit(self, index: int):
        if not self.complete or not 0 <= index < len(self.questions):
            raise ValueError('This answer cannot be edited.')
        self.index = index
        self.editing = True

    def summary(self):
        lines = [f'Project type: {TYPES[self.kind]}']
        for q in self.questions:
            lines.append(f'{q.title}: {self.answers.get(q.key) or "Not provided"}')
        return '\n\n'.join(lines)
