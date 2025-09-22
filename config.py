import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    TELEGRAM_BOT_TOKEN = os.getenv('TG_BYAKBYAKKNIT_BOT_TOKEN')

    ALLOWED_TG_IDS = os.getenv('ALLOWED_TG_IDS')

    TRELLO_API_KEY = os.getenv('TRELLO_API_KEY')
    TRELLO_TOKEN = os.getenv('TRELLO_TOKEN')
    TRELLO_BOARD_ID = os.getenv('TRELLO_BOARD_ID')
    TRELLO_LIST = os.getenv('TRELLO_LIST')
    TRELLO_CUSTOM_FIELD_NAME = os.getenv('TRELLO_CUSTOM_FIELD_NAME')

    NOTIFICATION_BOT_TOKEN = os.getenv('TG_FALKOV_NOTIFICATION_BOT_TOKEN')
    NOTIFICATION_CHAT_ID = os.getenv('TG_FALKOV_CHAT_ID')

    REQUIRED_FIELDS = ["имя карточки"]
    TELEGRAM_USER_FIELD = "telegram пользователь"

    DEV_OR_PROD = 'PROD'   # DEV | PROD - куда пишем логи

    if DEV_OR_PROD == 'DEV':
        LOG_TO_FILE = False
        LOG_LEVEL = 'INFO'
    elif DEV_OR_PROD == 'PROD':
        LOG_TO_FILE = True
        LOG_LEVEL = 'WARNING'
        LOG_FILE = 'logs.log'
    else:
        raise ValueError(
            "DEV_OR_PROD in 'config.py' must be 'DEV' or 'PROD'")


def validate_config():
    required_vars = {
        'TRELLO_API_KEY': Config.TRELLO_API_KEY,
        'TRELLO_TOKEN': Config.TRELLO_TOKEN,
        'TRELLO_BOARD_ID': Config.TRELLO_BOARD_ID,
        'TRELLO_LIST': Config.TRELLO_LIST,
        'TRELLO_CUSTOM_FIELD_NAME': Config.TRELLO_CUSTOM_FIELD_NAME,
        'TELEGRAM_BOT_TOKEN': Config.TELEGRAM_BOT_TOKEN
    }

    missing_vars = [var for var, value in required_vars.items() if not value]

    if missing_vars:
        raise ValueError(
            f"Missing required environment variables: {', '.join(missing_vars)}")
