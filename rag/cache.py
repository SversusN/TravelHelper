# bot/cache.py
"""
Модуль для кеширования ответов RAG-ассистента.
Позволяет ускорить обработку повторяющихся вопросов.
Кеш сохраняется на диск при завершении работы и загружается при старте.
"""

import pickle
import atexit
from pathlib import Path
from typing import Optional


# Путь к файлу кеша
CACHE_FILE = Path("data/cache.pkl")

# Максимальное количество закешированных ответов
CACHE_MAX_ITEMS = 256


class SimpleCache:
    """
    Простой LRU-кеш (Least Recently Used) для строковых ключей и значений.
    Поддерживает ограниченный размер и автоматическое удаление старых записей.
    """

    def __init__(self, max_items: int = CACHE_MAX_ITEMS):
        self.max_items = max_items
        self._cache: dict[str, str] = {}  # ключ -> ответ
        self._keys_order: list[str] = []  # для отслеживания порядка использования

    def get(self, key: str) -> Optional[str]:
        """Возвращает значение по ключу и обновляет его приоритет (LRU)."""
        if key in self._cache:
            # Перемещаем ключ в конец (сделать "свежим")
            self._keys_order.remove(key)
            self._keys_order.append(key)
            return self._cache[key]
        return None

    def set(self, key: str, value: str) -> None:
        """Добавляет или обновляет значение. Удаляет старые записи при переполнении."""
        if key in self._cache:
            # Обновляем существующий ключ
            self._keys_order.remove(key)
        elif len(self._cache) >= self.max_items:
            # Удаляем самый старый (первый в списке)
            oldest_key = self._keys_order.pop(0)
            del self._cache[oldest_key]

        self._cache[key] = value
        self._keys_order.append(key)

    def clear(self) -> None:
        """Очищает весь кеш."""
        self._cache.clear()
        self._keys_order.clear()


# ШАГ 1: Создаём глобальный экземпляр кеша
# ВАЖНО: объявляем ДО atexit, чтобы избежать "undefined variable"
global_cache = SimpleCache(max_items=CACHE_MAX_ITEMS)


# ШАГ 2: Загружаем сохранённый кеш с диска (если есть)
def load_cache(filepath: Path = CACHE_FILE) -> dict[str, str]:
    """
    Загружает кеш из файла.
    Возвращает словарь или пустой dict при ошибке/отсутствии файла.
    """
    try:
        if filepath.exists():
            with open(filepath, 'rb') as f:
                data = pickle.load(f)
            if isinstance(data, dict):
                print(f"Кеш загружен: {len(data)} элементов")
                return data
            else:
                print("Некорректный формат кеша, создаём новый")
                return {}
        else:
            print("Файл кеша не найден - будет создан при выходе")
            return {}
    except Exception as e:
        print(f"Ошибка при загрузке кеша: {e}")
        return {}


# Загружаем данные и наполняем кеш
_cached_data = load_cache()
for key, value in _cached_data.items():
    if isinstance(key, str) and isinstance(value, str):
        global_cache.set(key, value)


# ШАГ 3: Функция сохранения кеша при выходе
def save_cache_on_exit(cache: SimpleCache, filepath: Path = CACHE_FILE) -> None:
    """
    Сохраняет кеш на диск при завершении программы.
    Автоматически создаёт папку, если её нет.
    """
    try:
        # Создаём папку data/, если не существует
        filepath.parent.mkdir(parents=True, exist_ok=True)

        # Сохраняем только словарь _cache
        with open(filepath, 'wb') as f:
            pickle.dump(cache._cache, f)
        print(f"Кеш сохранён в: {filepath}")
    except Exception as e:
        print(f"Не удалось сохранить кеш: {e}")


# ШАГ 4: Регистрируем функцию, которая вызовется при выходе
# ВАЖНО: global_cache уже объявлен - всё в порядке!
atexit.register(save_cache_on_exit, global_cache)


# (Опционально) Для отладки: печать состояния кеша
def print_cache_stats():
    """Печатает текущее количество элементов в кеше."""
    print(f"Текущий размер кеша: {len(global_cache._cache)} / {CACHE_MAX_ITEMS}")
