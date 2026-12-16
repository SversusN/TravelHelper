"""
Клиент для взаимодействия с вашим Qwen-прокси (API v2).
Поддерживает продолжение диалога в одном чате через chatId + parentId.
История хранится на сервере - клиент сохраняет только chatId и parentId.
"""

import requests
import uuid
from typing import Dict, Optional, Any, Tuple


class LocalAPIClient:
    def __init__(self, base_url: str = "http://194.48.141.20:3264"):
        """
        :param base_url: Базовый URL прокси (без /api - он добавится автоматически)
        """
        self.base_url = base_url.rstrip("/")
        # Состояние диалога: чат один на весь клиент (как у вас в Go)
        self._chat_id: Optional[str] = None      # UUID чата
        self._parent_id: Optional[str] = None    # parentId для следующего запроса

    def _request(self, method: str, endpoint: str, **kwargs) -> Dict[str, Any]:
        """Универсальный HTTP-запрос с обработкой ошибок."""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        try:
            response = requests.request(method, url, timeout=120, **kwargs)
            if response.status_code == 200:
                return {"success": True, "data": response.json()}
            else:
                error_preview = response.text[:250].replace("\n", " ").strip()
                return {
                    "success": False,
                    "status_code": response.status_code,
                    "error": f"HTTP {response.status_code}: {error_preview}..."
                }
        except Exception as e:
            return {"success": False, "error": str(e)}

    def get_models(self) -> list:
        """Получить список моделей через /api/models."""
        result = self._request("GET", "/api/models")
        if result["success"]:
            try:
                return [m["id"] for m in result["data"].get("models", [])]
            except Exception as e:
                return ["qwen-max-latest", "qwen-plus", "qwen-turbo"]
        else:
            return ["qwen-max-latest", "qwen-plus", "qwen-turbo"]  # fallback

    def reset_chat(self) -> None:
        """Сбросить чат - начать новый диалог."""
        self._chat_id = None
        self._parent_id = None

    def chat(
        self,
        message: str,
        model: str = "qwen-max-latest",
        temperature: float = 0.7,
    ) -> Tuple[str, bool]:
        """
        Отправить сообщение в текущий чат (или начать новый).

        :param message: текст сообщения
        :param model: модель для генерации
        :param temperature: температура
        :return: (ответ, успешность)
        """
        # Формируем запрос в OpenAI-совместимом формате + chatId/parentId
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": message}],
            "temperature": temperature,
        }

        # Передаём chatId и parentId, если есть
        if self._chat_id:
            payload["chatId"] = self._chat_id
        if self._parent_id:
            payload["parentId"] = self._parent_id

        # Отправляем в /api/chat/completions
        result = self._request("POST", "/api/chat/completions", json=payload)

        if not result["success"]:
            error = result.get("error", "неизвестная ошибка")
            return f"Ошибка LLM: {error}", False

        # Парсим ответ
        try:
            data = result["data"]
            # Извлекаем chatId и parentId из ответа - они ОБЯЗАТЕЛЬНЫ
            new_chat_id = data.get("chatId")
            new_parent_id = data.get("parentId")

            if not new_chat_id or not new_parent_id:
                return f"Ответ без chatId/parentId: {data}", False

            # Обновляем состояние
            self._chat_id = new_chat_id
            self._parent_id = new_parent_id

            # Извлекаем текст
            content = data["choices"][0]["message"]["content"]
            return content.strip(), True

        except (KeyError, IndexError, TypeError) as e:
            return f"Ошибка парсинга: {e}. Raw: {result['data']}", False

    def get_chat_state(self) -> dict:
        """Для отладки: вернуть текущее состояние чата."""
        return {
            "chat_id": self._chat_id,
            "parent_id": self._parent_id,
        }
