import requests
import logging
from typing import Tuple, Optional, Dict, Any, List
from datetime import datetime

logger = logging.getLogger(__name__)


class TrelloManager:
    def __init__(self, api_key: str, token: str, board_id: str, custom_field_name: str, base_url: str = "https://api.trello.com/1"):
        self.api_key = api_key
        self.token = token
        self.board_id = board_id
        self.custom_field_name = custom_field_name
        self.base_url = base_url
        self.auth_params = {"key": api_key, "token": token}
        self.custom_fields_cache = {}
        self.lists_cache = {}
        self.board_name_cache = None

    def get_list_id(self, board_id: str, list_name: str) -> Optional[str]:
        if not self.lists_cache:
            self._fetch_lists(board_id)

        for list_item in self.lists_cache:
            if list_item['name'].lower() == list_name.lower():
                return list_item['id']
        logger.warning(f"Список '{list_name}' не найден в доске")
        return None

    def get_custom_field_id(self, board_id: str, field_name: str) -> Optional[str]:
        if not self.custom_fields_cache:
            self._fetch_custom_fields(board_id)

        field_name_lower = field_name.lower()
        if field_name_lower in self.custom_fields_cache:
            return self.custom_fields_cache[field_name_lower]['id']
        logger.warning(f"Кастомное поле '{field_name}' не найдено на доске")
        return None

    def get_custom_fields(self, board_id: str) -> Dict[str, Any]:
        """Публичный метод для получения всех кастомных полей с кэшированием."""
        if not self.custom_fields_cache:
            self._fetch_custom_fields(board_id)
        return self.custom_fields_cache

    def _fetch_custom_fields(self, board_id: str):
        url = f"{self.base_url}/boards/{board_id}/customFields"
        try:
            response = requests.get(url, params=self.auth_params, timeout=10)
            response.raise_for_status()
            fields = response.json()
            for field in fields:
                self.custom_fields_cache[field['name'].lower()] = field
            logger.info("Кэш кастомных полей обновлен.")
        except requests.exceptions.RequestException as e:
            logger.error(f"Ошибка при получении кастомных полей: {e}")

    def _fetch_lists(self, board_id: str):
        url = f"{self.base_url}/boards/{board_id}/lists"
        try:
            response = requests.get(url, params=self.auth_params, timeout=10)
            response.raise_for_status()
            self.lists_cache = response.json()
            logger.info("Кэш списков Trello обновлен.")
        except requests.exceptions.RequestException as e:
            logger.error(f"Ошибка при получении списков: {e}")

    def get_cards_from_list(self, list_id: str, custom_field_id: str) -> List[str]:
        url = f"{self.base_url}/lists/{list_id}/cards"
        params = {
            "customFieldItems": "true",
            **self.auth_params
        }
        found_values = []
        try:
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            cards = response.json()
            for card in cards:
                for item in card.get("customFieldItems", []):
                    if item.get("idCustomField") == custom_field_id:
                        value = item.get("value", {}).get("text", "")
                        if value:
                            found_values.append(value)
            return found_values
        except requests.exceptions.RequestException as e:
            logger.error(f"Ошибка при получении карточек: {e}")
            return []

    def get_all_lists_with_card_count(self, board_id: str) -> list:
        url = f"{self.base_url}/boards/{board_id}/lists"
        params = {
            **self.auth_params,
            "cards": "open",
            "card_fields": "id"
        }
        try:
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            lists_data = response.json()
            return [
                {"name": lst["name"], "id": lst["id"], "card_count": len(lst.get("cards", []))}
                for lst in lists_data
            ]
        except requests.exceptions.RequestException as e:
            logger.error(f"Ошибка при получении списков с количеством карточек: {e}")
            return []

    def get_board_name(self, board_id: str) -> str:
        if self.board_name_cache:
            return self.board_name_cache
        url = f"{self.base_url}/boards/{board_id}"
        try:
            response = requests.get(url, params=self.auth_params, timeout=10)
            response.raise_for_status()
            self.board_name_cache = response.json().get("name", "Доска")
            return self.board_name_cache
        except requests.exceptions.RequestException as e:
            logger.error(f"Ошибка при получении имени доски: {e}")
            return "Доска"

    def set_custom_field_value(self, card_id: str, field_id: str, field_type: str, value: Any) -> bool:
        try:
            url = f"{self.base_url}/card/{card_id}/customField/{field_id}/item"

            # Логика форматирования данных в зависимости от типа поля
            if field_type == 'text':
                data = {"value": {"text": str(value)}}
            elif field_type == 'number':
                data = {"value": {"number": str(value)}}
            elif field_type == 'date':
                # Преобразование строки "ДД.ММ.ГГГГ" в формат ISO 8601
                date_object = datetime.strptime(str(value), '%d.%m.%Y')
                # Добавляем 'Z' для обозначения UTC, как требует Trello
                formatted_date = date_object.isoformat() + 'Z'
                data = {"value": {"date": formatted_date}}
            else:
                logger.warning(f"Неподдерживаемый тип поля '{field_type}'. Пропускаем.")
                return False

            response = requests.put(url, params=self.auth_params, json=data, timeout=10)
            response.raise_for_status()
            return True
        except requests.exceptions.RequestException as e:
            logger.error(f"Ошибка при установке значения поля: {e}")
            return False
        except ValueError as e:
            logger.error(f"Ошибка форматирования даты для поля '{field_type}': {e}")
            return False

    def create_card_with_custom_fields(self, list_id: str, name: str, desc: str, custom_fields_data: Dict[str, Dict[str, Any]], board_id: str) -> Tuple[bool, Any]:
        url = f"{self.base_url}/cards"
        params = {
            "idList": list_id,
            "name": name,
            "desc": desc,
            "pos": "top",
            **self.auth_params
        }

        try:
            response = requests.post(url, params=params, timeout=10)
            response.raise_for_status()
            card_data = response.json()
            card_id = card_data['id']

            # Установка значений кастомных полей
            if custom_fields_data:
                # Обновляем кэш полей перед использованием
                self.get_custom_fields(board_id)

                for field_name, field_info in custom_fields_data.items():
                    # Получаем информацию о поле из кэша
                    cached_field = self.custom_fields_cache.get(field_name.lower())
                    if cached_field:
                        field_type = cached_field.get('type')
                        success = self.set_custom_field_value(
                            card_id, field_info['id'], field_type, field_info['value']
                        )
                        if success:
                            logger.info(f"Успешно заполнено поле: {field_name}")
                        else:
                            logger.warning(f"Не удалось установить поле {field_name}")
                    else:
                        logger.warning(
                            f"Информация о поле '{field_name}' не найдена в кэше. Пропускаем.")

            logger.info(f"Карточка создана с кастомными полями: {name}")
            return True, card_data

        except requests.exceptions.RequestException as e:
            logger.error(f"Ошибка соединения при создании карточки: {e}")
            return False, str(e)
