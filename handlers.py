import logging
import re
from typing import Dict, Any, Optional, Tuple, List
from datetime import datetime
from collections import Counter

from aiogram import types, Bot, F
from aiogram.filters import Command
from aiogram.types import Message, InlineKeyboardButton, CallbackQuery, KeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder, ReplyKeyboardMarkup

from trello_manager import TrelloManager
from config import Config
from utils import parse_message, format_card_description, validate_required_fields, format_output, format_list_stats_output, send_notification, is_user_allowed

logger = logging.getLogger(__name__)

trello_manager = None
notification_bot = None

# Глобальная переменная для хранения списка имён Trello
trello_list_names = []
# Список кнопок для главного меню
MAIN_MENU_BUTTONS = ["Статистика по всем спискам", "Статистика пряжи",
                     "Создать карточку trello", "Создать excel файл"]
# Переменная для отслеживания состояния пользователя
user_state = {}


def setup_handlers(dp, manager: TrelloManager, bot: Bot):
    global trello_manager
    global notification_bot
    trello_manager = manager
    notification_bot = bot

    # Получаем имена всех списков Trello при запуске
    global trello_list_names
    try:
        lists_data = trello_manager.get_all_lists_with_card_count(Config.TRELLO_BOARD_ID)
        trello_list_names = [list_item['name'] for list_item in lists_data]
        logger.info("Список имён Trello успешно получен.")
    except Exception as e:
        logger.error(f"Не удалось получить список имён Trello: {e}")

    # Регистрация обработчиков
    dp.message.register(cmd_start, Command("start"))
    dp.message.register(cmd_help, Command("help"))
    dp.message.register(cmd_fields, Command("fields"))
    dp.message.register(handle_main_menu_buttons, F.text.in_(MAIN_MENU_BUTTONS))
    dp.message.register(handle_return_to_main_menu, F.text == "Возврат в основное меню")
    dp.message.register(handle_list_message, F.text.in_(trello_list_names))
    dp.message.register(handle_create_card_message)

    return dp


# Функция для построения главного меню
def build_main_reply_keyboard() -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    for button_text in MAIN_MENU_BUTTONS:
        builder.add(KeyboardButton(text=button_text))
    builder.adjust(2)
    return builder.as_markup(resize_keyboard=True)


# Обработка команды start ---------------------------------
async def cmd_start(message: Message):
    if not is_user_allowed(message.from_user.id):
        await message.answer("У вас нет доступа к этому боту 😢")
        return

    user_id = message.from_user.id
    user_state[user_id] = "main_menu"
    welcome_text = "👋 <b>Привет! Я бот для работы с Trello.</b>\n\n" \
                   "Выберите одну из опций в меню ниже:"
    await message.answer(welcome_text, parse_mode="HTML", reply_markup=build_main_reply_keyboard())


# Обработка команды help ----------------------------------
async def cmd_help(message: Message):
    if not is_user_allowed(message.from_user.id):
        await message.answer("У вас нет доступа к этому боту 😢")
        return

    help_text = """Для создания карточки trello:

Отправьте сообщение с данными заказа в таком формате:

"имя карточки": "Название заказа"
"дата заказа": "10.09.2025"
"крайний срок": "25.10.2025"
"клиент": "Имя клиента"
"цвет": "цвет"
"телефон": "+7 XXX XXX XXXX"
"дополнительно": "информация"

Обязательное поле: имя карточки

Используйте /fields чтобы посмотреть доступные кастомные поля"""
    await message.answer(help_text, parse_mode="HTML")


# Обработка команды fields --------------------------------
async def cmd_fields(message: Message):
    if not is_user_allowed(message.from_user.id):
        await message.answer("У вас нет доступа к этому боту 😢")
        return

    try:
        custom_fields = trello_manager.get_custom_fields(Config.TRELLO_BOARD_ID)
        if custom_fields:
            fields_list = "\n".join(
                [f"• {field_name} ({field_info['type']})" for field_name, field_info in custom_fields.items()])
            response_text = f"<b>Доступные кастомные поля на доске:</b>\n\n{fields_list}\n\n<b>Всего полей:</b> {len(custom_fields)}"

            telegram_field_lower = Config.TELEGRAM_USER_FIELD.lower()
            if telegram_field_lower in custom_fields:
                response_text += f"\n\n✅ <b>Поле для Telegram пользователя найдено:</b> '{Config.TELEGRAM_USER_FIELD}'"
            else:
                response_text += f"\n\nℹ️ <b>Поле для Telegram пользователя не найдено:</b> '{Config.TELEGRAM_USER_FIELD}'. Имя пользователя будет добавляться только в описание."

            await message.answer(response_text, parse_mode="HTML", reply_markup=build_main_reply_keyboard())
        else:
            await message.answer("❌ <b>Не удалось получить кастомные поля или их нет на доске</b>",
                                 reply_markup=build_main_reply_keyboard())
    except Exception as e:
        await message.answer(f"❌ <b>Ошибка при получении кастомных полей:</b> {e}",
                             reply_markup=build_main_reply_keyboard())


# Обработка кнопок главного меню
async def handle_main_menu_buttons(message: Message):
    if not is_user_allowed(message.from_user.id):
        await message.answer("У вас нет доступа к этому боту 😢")
        return

    text = message.text
    user_id = message.from_user.id
    if text == "Статистика по всем спискам":
        await handle_all_lists_stats_reply(message)
    elif text == "Статистика пряжи":
        user_state[user_id] = "pryazha_stats"
        keyboard = await build_lists_keyboard()
        await message.answer("Выберите список для получения статистики по цветам:", reply_markup=keyboard)
    elif text == "Создать карточку trello":
        user_state[user_id] = "create_card"
        await handle_create_card_button(message)
    elif text == "Создать excel файл":
        await handle_excel_button(message)


# Обработка кнопки "Создать карточку trello"
async def handle_create_card_button(message: Message):
    if not is_user_allowed(message.from_user.id):
        await message.answer("У вас нет доступа к этому боту 😢")
        return

    user_id = message.from_user.id
    user_state[user_id] = "create_card"

    welcome_text = """<b>Для создания карточки trello:</b>

    Отправьте сообщение с данными заказа в таком формате:

    "имя карточки": "Название заказа"
    "дата заказа": "10.09.2025"
    "крайний срок": "25.10.2025"
    "клиент": "Имя клиента"
    "цвет": "цвет"
    "телефон": "+7 XXX XXX XXXX"
    "дополнительно": "информация"

    Обязательное поле: имя карточки

    Используйте /fields чтобы посмотреть доступные кастомные поля"""

    keyboard = types.ReplyKeyboardRemove()
    await message.answer(welcome_text, parse_mode="HTML", reply_markup=keyboard)


# Обработка сообщения для создания карточки (если пользователь в режиме "create_card")
async def handle_create_card_message(message: Message):
    if not is_user_allowed(message.from_user.id):
        await message.answer("У вас нет доступа к этому боту 😢")
        return

    user_id = message.from_user.id
    if user_state.get(user_id) != "create_card":
        return

    try:
        data = parse_message(message.text)
        logger.info(f"Распарсенные данные: {data}")

        is_valid, missing_fields = validate_required_fields(data, Config.REQUIRED_FIELDS)
        if not is_valid:
            await message.answer(
                f"❌ <b>Отсутствует обязательное поле:</b> {', '.join(missing_fields)}\n\n"
                "<b>Используйте</b> /help <b>для просмотра формата.</b>", parse_mode="HTML",
                reply_markup=build_main_reply_keyboard()
            )
            return

        list_id = trello_manager.get_list_id(Config.TRELLO_BOARD_ID, Config.TRELLO_LIST)
        if not list_id:
            await message.answer("❌ <b>Не удалось найти указанный список в Trello. Проверьте настройки.</b>",
                                 parse_mode="HTML", reply_markup=build_main_reply_keyboard())
            return

        user_info = f"@{message.from_user.username}" if message.from_user.username else f"{message.from_user.first_name} {message.from_user.last_name or ''}".strip()
        data['telegram пользователь'] = user_info

        card_name = data['имя карточки']
        card_description = format_card_description(data)

        custom_fields = trello_manager.get_custom_fields(Config.TRELLO_BOARD_ID)

        custom_fields_data = {}
        field_mapping = {
            "дата заказа": "дата заказа",
            "крайний срок": "крайний срок",
            "клиент": "клиент",
            "цвет": "цвет",
            "имя": "имя",
            "телефон": "телефон",
            "telegram пользователь": Config.TELEGRAM_USER_FIELD.lower()
        }

        for message_field, field_value in data.items():
            if message_field == "имя карточки":
                continue
            trello_field = field_mapping.get(message_field, message_field)
            if trello_field in custom_fields:
                custom_fields_data[trello_field] = {
                    'id': custom_fields[trello_field]['id'],
                    'type': custom_fields[trello_field]['type'],
                    'value': field_value
                }

        success, result = trello_manager.create_card_with_custom_fields(
            list_id, card_name, card_description, custom_fields_data, Config.TRELLO_BOARD_ID)

        if success:
            card_url = result.get('shortUrl', result.get('url', ''))
            filled_fields = list(custom_fields_data.keys())
            response_text = f"✅ <b>Карточка успешно создана в Trello!</b>\n\n<b>📋 Название:</b> {card_name}\n<b>🔗 Ссылка:</b> {card_url}"
            if filled_fields:
                response_text += f"\n<b>📊 Заполнены кастомные поля:</b> {', '.join(filled_fields)}"
            description_only_fields = [field for field in data.keys()
                                       if field != "имя карточки" and field not in field_mapping and field_mapping.get(field) not in custom_fields_data]
            if description_only_fields:
                response_text += f"\n<b>📝 Только в описании:</b> {', '.join(description_only_fields)}"
            response_text += f"\n<b>👤 Создал:</b> {user_info}"
            await message.answer(response_text, parse_mode="HTML", reply_markup=build_main_reply_keyboard())
        else:
            await message.answer(f"❌ <b>Ошибка при создании карточки:</b> {result}",
                                 parse_mode="HTML", reply_markup=build_main_reply_keyboard())
    except Exception as e:
        logger.error(f"Ошибка при обработке сообщения: {e}", exc_info=True)
        await message.answer(
            "❌ <b>Произошла ошибка при обработке сообщения.</b> Проверьте формат и попробуйте еще раз.\n\n"
            "<b>Используйте</b> /help <b>для просмотра формата.</b>", parse_mode="HTML",
            reply_markup=build_main_reply_keyboard()
        )
    finally:
        user_state[user_id] = "main_menu"


# Обработка кнопки "Создать excel файл" (заглушка)
async def handle_excel_button(message: Message):
    if not is_user_allowed(message.from_user.id):
        await message.answer("У вас нет доступа к этому боту 😢")
        return

    await message.answer("🛠️ <b>Функционал по созданию Excel-файлов находится в разработке.</b>",
                         parse_mode="HTML", reply_markup=build_main_reply_keyboard())


# Обработчик для кнопки "Статистика по всем спискам"
async def handle_all_lists_stats_reply(message: Message):
    if not is_user_allowed(message.from_user.id):
        await message.answer("У вас нет доступа к этому боту 😢")
        return

    try:
        await message.answer(text="Запрашиваю статистику по всем спискам...", reply_markup=types.ReplyKeyboardRemove())

        lists_data = trello_manager.get_all_lists_with_card_count(Config.TRELLO_BOARD_ID)
        if lists_data:
            board_name = trello_manager.get_board_name(Config.TRELLO_BOARD_ID)
            result_text = format_list_stats_output(lists_data, board_name)
            await message.answer(f"```{result_text}```", parse_mode="MarkdownV2",
                                 reply_markup=build_main_reply_keyboard())
        else:
            await message.answer("Не удалось получить данные по спискам.",
                                 reply_markup=build_main_reply_keyboard())

    except Exception as e:
        await message.answer(f"Произошла ошибка: {e}",
                             reply_markup=build_main_reply_keyboard())
        logging.error(f"Ошибка в обработчике all_lists_stats: {e}")


# Обработчик для кнопок-списков
async def handle_list_message(message: Message):
    if not is_user_allowed(message.from_user.id):
        await message.answer("У вас нет доступа к этому боту 😢")
        return

    user_id = message.from_user.id
    if user_state.get(user_id) != "pryazha_stats":
        return

    list_name = message.text
    await get_list_stats_and_reply(message, list_name)


# Обработчик для кнопки "Возврат в основное меню"
async def handle_return_to_main_menu(message: Message):
    if not is_user_allowed(message.from_user.id):
        await message.answer("У вас нет доступа к этому боту 😢")
        return

    user_id = message.from_user.id
    user_state[user_id] = "main_menu"
    await message.answer("Возвращаю вас в основное меню.", reply_markup=build_main_reply_keyboard())


# Вспомогательная функция для получения статистики и ответа
async def get_list_stats_and_reply(message: Message, list_name: str):
    try:
        await message.answer(f"Запрашиваю данные из списка '{list_name}'...")

        custom_field_id = trello_manager.get_custom_field_id(
            Config.TRELLO_BOARD_ID, Config.TRELLO_CUSTOM_FIELD_NAME)
        if not custom_field_id:
            await message.answer(f"Кастомное поле '{Config.TRELLO_CUSTOM_FIELD_NAME}' не найдено на доске.",
                                 reply_markup=await build_lists_keyboard())
            return

        list_id = trello_manager.get_list_id(Config.TRELLO_BOARD_ID, list_name)
        if not list_id:
            await message.answer(f"Список '{list_name}' не найден на доске.",
                                 reply_markup=await build_lists_keyboard())
            return

        values = trello_manager.get_cards_from_list(list_id, custom_field_id)

        if values:
            result_text = format_output(values, list_name)
            await message.answer(f"```{result_text}```", parse_mode="MarkdownV2")
            await message.answer("Выберите следующий список или вернитесь в главное меню:",
                                 reply_markup=await build_lists_keyboard())
        else:
            await message.answer(f"В списке '{list_name}' не найдено ни одной карточки с заполненным полем '{Config.TRELLO_CUSTOM_FIELD_NAME}'.",
                                 reply_markup=await build_lists_keyboard())

    except Exception as e:
        await message.answer(f"Произошла ошибка: {e}",
                             reply_markup=await build_lists_keyboard())
        logging.error(f"Ошибка в get_list_stats_and_reply: {e}")


# Функция для динамического построения клавиатуры со списками
async def build_lists_keyboard() -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()

    for list_name in trello_list_names:
        builder.add(KeyboardButton(text=list_name))

    builder.add(KeyboardButton(text="Возврат в основное меню"))

    builder.adjust(3, repeat=True)

    return builder.as_markup(resize_keyboard=True)
