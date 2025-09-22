import os
import asyncio

from aiogram import Bot, Dispatcher, types
from aiogram.enums import ParseMode

from trello_manager import TrelloManager
from config import Config, validate_config
from handlers import setup_handlers
from logging_setup import setup_logging


async def main():
    try:
        # Настройка логирования
        import logging
        setup_logging()
        logger = logging.getLogger(__name__)

        # Проверка переменных окружения
        validate_config()
        logger.info("Конфигурация проверена успешно")

        # Инициализация бота и диспетчера
        bot = Bot(token=Config.TELEGRAM_BOT_TOKEN)
        dp = Dispatcher()

        # Инициализация менеджера Trello
        trello_manager = TrelloManager(
            Config.TRELLO_API_KEY,
            Config.TRELLO_TOKEN,
            Config.TRELLO_BOARD_ID,
            Config.TRELLO_CUSTOM_FIELD_NAME
        )

        # Настройка обработчиков
        dp = setup_handlers(dp, trello_manager, bot)
        logger.info("Обработчики настроены")

        # Регистрация команд меню
        await bot.delete_my_commands()  # сначала удалить прежние команды
        commands = [
            types.BotCommand(command="start", description="Начать работу с ботом"),
            types.BotCommand(command="help", description="Получить справку по использованию"),
            types.BotCommand(command="fields", description="Показать доступные поля Trello")
        ]
        await bot.set_my_commands(commands)
        logger.info("Команды меню зарегистрированы")

        # Запускаем бота
        logger.info("Бот запущен")
        await dp.start_polling(bot)

    except Exception as e:
        import logging
        logging.error(f"Ошибка при запуске бота: {e}", exc_info=True)


if __name__ == "__main__":
    asyncio.run(main())
