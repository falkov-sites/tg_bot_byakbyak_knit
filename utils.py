import re
import logging
import os
from collections import Counter
from datetime import datetime
from typing import Dict, Optional, Tuple, List

from aiogram import Bot
from dotenv import load_dotenv

from config import Config

logger = logging.getLogger(__name__)

load_dotenv()

ENABLE_NOTIFICATIONS = True
NOTIFICATION_BOT_TOKEN = os.getenv('TG_FALKOV_NOTIFICATION_BOT_TOKEN')
NOTIFICATION_CHAT_ID = os.getenv('TG_FALKOV_CHAT_ID')

# Проверяем, есть ли токены для бота-уведомлятора
if NOTIFICATION_BOT_TOKEN and NOTIFICATION_CHAT_ID:
    notification_bot = Bot(token=NOTIFICATION_BOT_TOKEN)
else:
    notification_bot = None
    logger.warning(
        "Переменные TG_FALKOV_NOTIFICATION_BOT_TOKEN или TG_FALKOV_CHAT_ID не найдены. Уведомления будут отключены.")
    ENABLE_NOTIFICATIONS = False


# Парсинг сообщения и извлечение данных
def parse_message(text: str) -> Dict[str, str]:
    data = {}
    text = text.strip()
    lines = text.split('\n')
    for line in lines:
        line = line.strip()
        if not line:
            continue
        quoted_match = re.match(r'\"([^\"]+)\":\s*\"([^\"]+)\"', line, re.IGNORECASE)
        if quoted_match:
            field_name = quoted_match.group(1).strip().lower()
            field_value = quoted_match.group(2).strip()
            if field_name in ['дата заказа', 'крайний срок']:
                field_value = field_value.replace('"', '').replace("'", "").split()[0]
            data[field_name] = field_value
            logger.info(f"Обнаружено поле (с кавычками): {field_name} = {field_value}")
            continue
        unquoted_match = re.match(r'([^:]+):\s*(.+)', line, re.IGNORECASE)
        if unquoted_match:
            field_name = unquoted_match.group(1).strip().lower()
            field_value = unquoted_match.group(2).strip()
            data[field_name] = field_value
            logger.info(f"Обнаружено поле (без кавычек): {field_name} = {field_value}")
    return data


# Форматирование описания карточки
def format_card_description(data: Dict[str, str]) -> str:
    description = f"""📋 **Детали заказа:**\n\n"""
    fields_mapping = {
        "имя карточки": "📝 **Название карточки:**",
        "дата заказа": "📅 **Дата заказа:**",
        "крайний срок": "⏰ **Крайний срок:**",
        "клиент": "👥 **Клиент:**",
        "цвет": "🎨 **Цвет:**",
        "имя": "👤 **Имя:**",
        "телефон": "📞 **Телефон:**",
        "дополнительно": "📝 **Дополнительно:**",
        "telegram пользователь": "👤 **Создал:**"
    }
    for field_key, field_label in fields_mapping.items():
        if field_key in data:
            description += f"{field_label} {data[field_key]}\n"
    other_fields = [key for key in data.keys() if key not in fields_mapping]
    if other_fields:
        description += "\n📋 **Дополнительные поля:**\n"
        for field in other_fields:
            description += f"• **{field}:** {data[field]}\n"
    return description


# Проверка наличия обязательных полей
def validate_required_fields(data: Dict[str, str], required_fields: List[str]) -> Tuple[bool, List[str]]:
    missing_fields = [field for field in required_fields if field not in data]
    return not missing_fields, missing_fields


# Форматирование статистики по цветам
def format_output(values: list, list_name: str) -> str:
    total_count = len(values)
    unique_count = len(set(values))
    color_counts = Counter(values)
    sorted_colors = color_counts.most_common()
    output = []
    output.append("")
    output.append(f"СПИСОК: '{list_name}'")
    output.append("——————————————————————————————————————")
    output.append(f"{'ВСЕГО КАРТОЧЕК:   ':<16} {total_count:>4}")
    output.append(f"{'УНИКАЛЬНЫХ ЦВЕТОВ:':<16} {unique_count:>4}")
    output.append("\n🏆 РАСПРЕДЕЛЕНИЕ ЦВЕТОВ:")
    output.append("——————————————————————————————————————")
    output.append(f"{'Цвет':<22} | {'Кол':>4} | {'%':>6}")
    output.append("——————————————————————————————————————")
    for color, count in sorted_colors:
        percentage = (count / total_count) * 100
        output.append(f"{color:<22} | {count:>4} | {percentage:>5.1f}%")
    output.append("——————————————————————————————————————")
    return "\n".join(output)


# Форматирование статистики по спискам
def format_list_stats_output(lists_data: list, board_name: str = "Доска") -> str:
    total_cards = sum(list_data["card_count"] for list_data in lists_data)
    output = []
    output.append("")
    output.append(f"📊 СТАТИСТИКА ПО СПИСКАМ ДОСКИ '{board_name}'")
    output.append("——————————————————————————————————————")
    output.append(f"{'Список':<20} | {'Карточек':>8}")
    output.append("——————————————————————————————————————")
    for list_data in sorted(lists_data, key=lambda x: x["card_count"], reverse=True):
        output.append(f"{list_data['name']:<20} | {list_data['card_count']:>8}")
    output.append("——————————————————————————————————————")
    output.append(f"{'ВСЕГО КАРТОЧЕК:':<20} | {total_cards:>8}")
    output.append("——————————————————————————————————————")
    return "\n".join(output)


# Отправка уведомления
async def send_notification(user_id: int, username: str, list_name: str):
    if not ENABLE_NOTIFICATIONS or not notification_bot:
        return

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    message = f"**Новое нажатие на кнопку!**\n" \
        f"**Пользователь:** [{username}](tg://user?id={user_id})\n" \
        f"**Кнопка:** `{list_name}`\n" \
        f"**Время:** `{timestamp}`"
    try:
        await notification_bot.send_message(chat_id=NOTIFICATION_CHAT_ID, text=message, parse_mode="Markdown")
    except Exception as e:
        logging.error(f"Не удалось отправить уведомление: {e}")


# может ли этот юзер работать с этим ботом
def is_user_allowed(user_id: int) -> bool:
    if not Config.ALLOWED_TG_IDS:
        return True
    return str(user_id) in Config.ALLOWED_TG_IDS
