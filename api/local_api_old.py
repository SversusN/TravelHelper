# api/local_api.py
"""
Клиент для взаимодействия с локальным API на http://localhost:3264
Поддерживает чаты, историю и модели Qwen.
"""

import requests
from typing import Dict, Optional

class LocalAPIClient:
    def __init__(self, base_url: str = "http://localhost:3264/api"):
        self.base_url = base_url.rstrip("/")

    def _request(self, method: str, endpoint: str, **kwargs) -> Dict:
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        try:
            response = requests.request(method, url, timeout=60, **kwargs)
            if response.status_code == 200:
                return {"success": True, "data": response.json()}
            else:
                return {
                    "success": False,
                    "error": f"HTTP {response.status_code}: {response.text}"
                }
        except Exception as e:
            return {"success": False, "error": str(e)}

    def get_models(self) -> list:
        """Получить список доступных моделей"""
        result = self._request("GET", "/models")
        return result["data"] if result["success"] else []

    def create_chat(self) -> Optional[str]:
        """Создать новый чат и вернуть chatId"""
        result = self._request("POST", "/chats", json={})
        if result["success"]:
            return result["data"].get("chatId")
        return None

    def chat(self, message: str, model: str = None, chat_id: str = None) -> str:
        """
        Отправить сообщение.
        Если chat_id передан - сохраняется контекст.
        """
        payload = {"message": message}
        if model:
            payload["model"] = model
        if chat_id:
            payload["chatId"] = chat_id

        result = self._request("POST", "/chat", json=payload)
        if result["success"]:
            return result["data"].get("response", "Ответ пуст.")
        return f"Ошибка: {result['error']}"
