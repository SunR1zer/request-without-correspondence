"""Запуск: python -m bot"""
import logging
import os
import sqlite3
import sys

from dotenv import load_dotenv
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, MessageHandler, filters

from bot.config import ConfigError, load_config
from bot.handlers import callback, cancel, error_handler, my_id, resume, start, text_answer, unsupported
from bot.storage import Storage



def register_handlers(app):
    app.add_handler(CommandHandler('start', start, filters=filters.UpdateType.MESSAGE))
    app.add_handler(CommandHandler('cancel', cancel, filters=filters.UpdateType.MESSAGE))
    app.add_handler(CommandHandler('myid', my_id, filters=filters.UpdateType.MESSAGE))
    app.add_handler(CommandHandler('resume', resume, filters=filters.UpdateType.MESSAGE))
    app.add_handler(CallbackQueryHandler(callback))
    app.add_handler(MessageHandler(filters.UpdateType.MESSAGE & filters.TEXT & ~filters.COMMAND, text_answer))
    app.add_handler(MessageHandler(filters.UpdateType.MESSAGE & ~filters.COMMAND, unsupported))
    app.add_error_handler(error_handler)

def main():
    load_dotenv()
    try:
        config = load_config(os.environ)
    except ConfigError as exc:
        print(f'Ошибка настроек: {exc}', file=sys.stderr)
        return 1

    try:
        storage = Storage(config.database_path)
        storage.initialize()
    except (sqlite3.Error, OSError) as exc:
        print(f'Ошибка базы данных ({type(exc).__name__}). Проверьте DATABASE_PATH и права доступа.', file=sys.stderr)
        return 1

    logging.basicConfig(level=logging.WARNING, format='%(levelname)s: %(message)s')
    # HTTP-библиотека может выводить URL с токеном. Не включаем её подробные логи.
    logging.getLogger('httpx').setLevel(logging.WARNING)
    app = Application.builder().token(config.token).concurrent_updates(False).build()
    app.bot_data.update(storage=storage, recipient=config.recipient)
    register_handlers(app)
    print('Бот запущен. Для остановки нажмите Ctrl+C.', flush=True)
    app.run_polling()
    return 0


def safe_main():
    """Сообщаем тип и место неожиданного сбоя, не выводя содержимое ошибки."""
    try:
        return main()
    except Exception as exc:
        traceback = exc.__traceback__
        while traceback and traceback.tb_next:
            traceback = traceback.tb_next
        if traceback:
            filename = os.path.basename(traceback.tb_frame.f_code.co_filename)
            location = f'{filename}:{traceback.tb_lineno}'
        else:
            location = 'неизвестно'
        print(f'Непредвиденная ошибка программы ({type(exc).__name__}), место: {location}.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(safe_main())
