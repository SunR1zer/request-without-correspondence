"""Типы задач и вопросы анкеты: их удобно изменять отдельно от обработчиков."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Question:
    key: str
    title: str
    prompt: str
    required: bool = False


TYPES = {
    'site': 'Сайт или лендинг',
    'bot': 'Telegram-бот',
    'automation': 'Автоматизация или скрипт',
    'other': 'Другая задача',
}

ACTIONS = {
    'site': 'Что посетители должны делать на сайте?',
    'bot': 'Какие действия должен выполнять бот?',
    'automation': 'Что сейчас делается вручную и что должен выполнять скрипт?',
    'other': 'Какие действия или результат вы ожидаете от решения?',
}


def questions_for(kind: str) -> tuple[Question, ...]:
    return (
        Question('description', 'Задача и аудитория', 'Что нужно сделать и для кого?', True),
        Question('actions', 'Действия и результат', ACTIONS[kind], True),
        Question('materials', 'Примеры и материалы', 'Есть примеры, материалы или подробное задание? Можно прислать ссылки.'),
        Question('deadline', 'Сроки', 'Когда вы хотели бы получить результат?'),
        Question('budget', 'Бюджет', 'Какой у вас примерный бюджет?'),
        Question('contact', 'Контакт', 'Как с вами удобнее связаться? Например, @username или email.', True),
    )

# Для просмотра всех доступных вопросов без обращения к Telegram.
QUESTIONS = {kind: questions_for(kind) for kind in TYPES}
