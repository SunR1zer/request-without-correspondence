"""Project types and form questions, separated from handlers."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Question:
    key: str
    title: str
    prompt: str
    required: bool = False


TYPES = {
    'site': 'Website or landing page',
    'bot': 'Telegram bot',
    'automation': 'Automation or script',
    'other': 'Other project',
}

ACTIONS = {
    'site': 'What should visitors be able to do on the website?',
    'bot': 'What should the bot do?',
    'automation': 'What is currently done manually, and what should the script do?',
    'other': 'What actions or outcome do you expect?',
}


def questions_for(kind: str) -> tuple[Question, ...]:
    return (
        Question('description', 'Project and audience', 'What needs to be built, and for whom?', True),
        Question('actions', 'Actions and outcome', ACTIONS[kind], True),
        Question('materials', 'Examples and materials', 'Do you have examples, materials or a detailed brief? You can send links.'),
        Question('deadline', 'Timeline', 'When would you like the project completed?'),
        Question('budget', 'Budget', 'What is your approximate budget?'),
        Question('contact', 'Contact', 'How can I contact you? For example, @username or email.', True),
    )

# All available questions, without contacting Telegram.
QUESTIONS = {kind: questions_for(kind) for kind in TYPES}
