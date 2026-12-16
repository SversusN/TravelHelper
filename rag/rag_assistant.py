# rag/rag_assistant.py
import re
from bot.messages import RAG_JOKES
from .processor import DocumentProcessor  # Исправлен импорт
from .vector_db import VectorDatabase
import requests
from config import OLLAMA_API_URL, OLLAMA_MODEL, USE_LOCAL_API, LOCAL_API_URL, LOCAL_DEFAULT_MODEL
from rag.cache import global_cache
import hashlib
import random

joke_chance = 0.20
USER_CHAT_IDS = {}

class RAGAssistant:

    """Класс для управления всей RAG-системой: процессор + векторная БД."""

    def __init__(self, input_directory: str, chroma_dir: str):
        """
        Инициализирует RAG-систему.

        :param input_directory: Путь к папке с .txt файлами от DocumentProcessor.
        :param chroma_dir: Путь к директории для хранения ChromaDB.
        """
        self.processor = DocumentProcessor(input_directory)
        self.vector_db = VectorDatabase(chroma_dir)
        self.is_initialized = False


    def initialize(self, force_rebuild=False, chunk_size: int = 512, overlap: int = 50):  # force_rebuild=False по умолчанию
        """
        Инициализация базы: загрузка документов, чанкинг и сохранение в векторную БД.

        :param force_rebuild: Если True, пересоздает базу даже если она не пуста.
        :param chunk_size: Размер одного чанка в словах.
        :param overlap: Перекрытие между чанками в словах.
        """
        # Проверяем, нужно ли перестраивать
        if self.vector_db.collection.count() > 0 and not force_rebuild:
            print("Векторная база уже заполнена. Пропускаем инициализацию.")
            self.is_initialized = True
            return

        if force_rebuild:
            print("Принудительная перестройка векторной базы...")
            # Удаляем коллекцию, если она существует
            try:
                self.vector_db.client.delete_collection(self.vector_db.collection_name)
                self.vector_db.collection = self.vector_db.client.create_collection(self.vector_db.collection_name)
            except Exception as e:
                print(f"Ошибка при удалении коллекции: {e}")

        print("Загружаем и обрабатываем документы...")
        articles = self.processor.load_and_split_articles()

        if not articles:
            print("Нет документов для добавления в базу.")
            return

        print(f"Загружено {len(articles)} документов. Начинаем индексацию...")
        self.vector_db.add_documents(articles, chunk_size=chunk_size, overlap=overlap)
        self.is_initialized = True
        print("Инициализация завершена.")


    def _get_cache_key(self, question: str) -> str:
        """Создаёт хеш от нормализованного вопроса"""
        normalized = question.strip().lower()
        return hashlib.md5(normalized.encode('utf-8')).hexdigest()

    def _get_or_create_chat_id(self, user_id: int) -> str:
        """Возвращает chatId для пользователя. Создаёт новый чат при необходимости."""
        if user_id in USER_CHAT_IDS:
            print(f"Используем существующий чат: {USER_CHAT_IDS[user_id]}")
            return USER_CHAT_IDS[user_id]

        try:
            response = requests.post(f"{LOCAL_API_URL}/chats", timeout=30)
            if response.status_code == 200:
                chat_id = response.json().get("id")
                if chat_id:
                    USER_CHAT_IDS[user_id] = chat_id
                    print(f"Создан новый чат: {chat_id}")
                    return chat_id
        except Exception as e:
            print(f"Не удалось создать чат для user_{user_id}: {e}")

        return None  # Без истории

    def ask(self, question: str, user_id: int, top_k: int = 8) -> str:
        if not self.is_initialized:
            return "База данных ещё инициализируется. Подождите..."

        if not question or len(question.strip()) < 5:
            return "Пожалуйста, задайте более содержательный вопрос."

        # cache_key = self._get_cache_key(question)
        # cached_response = global_cache.get(cache_key)
        # if cached_response is not None:
        #     return cached_response + " (из кеша)"

        hits = self.vector_db.search(question, n_results=top_k)
        if not hits:
            answer = "Я не нашёл информации по вашему запросу."
           # global_cache.set(cache_key, answer)
            return answer

        context = "\n\n---\n\n".join([
            f"[{h['metadata'].get('title', 'Без названия')}]\n{h['content'][:500]}..."
            for h in hits
        ])

        prompt = f"""Ты - гид по Мурманской области. Отвечай на русском, точно по контексту.
Будь дружелюбным и старайся привлечь человека в Мурманск.
Рассказывай не кратко по делу. Не фантазируй. Не надо каждый раз здороваться или приветствовать, только если здороваются в запросе.
Используй разметку и разделения переводом каретки, если используется несколько вариантов. Не используй эмодзи.
Ответ должен быть читаемым и делиться на отдельные абзацы и пункты.
==================================================
ОФИЦИАЛЬНЫЙ КОНТЕКСТ (ЕДИНСТВЕННЫЙ ИСТОЧНИК)
==================================================
Контекст:
{context}

Вопрос: {question}

Правила:
- Если не знаешь - скажи: «Информация не найдена».
- Не придумывай.
- ВАЖНО: Никогда не используй теги <think> или подобные. Только чистый ответ.
- Не используй  '*'  и '#' символы.
"""

        try:
            if USE_LOCAL_API:
                # OpenAI-совместимый API с историей
               # chat_id = self._get_or_create_chat_id(user_id)
                url = f"{LOCAL_API_URL}/api/chat"

                # Формат OpenAI
                payload = {
                    "model": LOCAL_DEFAULT_MODEL,
                    "messages": [
                        {"role": "user", "content": prompt}
                    ],
                    # Параметры генерации передаются отдельно, если API их поддерживает
                }

                # Добавляем параметры генерации в payload, если они поддерживаются
                generation_params = {
                    "temperature": 0.7,
                    "top_p": 0.9,
                    "frequency_penalty": 0.5,
                    "presence_penalty": 0.5
                }

                payload.update(generation_params)

                # if chat_id:
                #     payload["chatId"] = chat_id  # если API поддерживает

                try:
                    response = requests.post(url, json=payload, timeout=120)
                    print(f"Status: {response.status_code}")
                    # print(f"Response: {response.text}")  # Для отладки - можно закомментировать

                    if response.status_code == 200:
                        data = response.json()
                        # Парсим OpenAI-формат
                        if 'choices' in data and len(data['choices']) > 0:
                            answer = data['choices'][0]['message']['content'].strip()
                            print(f"Ответ модели: {answer[:100]}...")
                        else:
                            answer = "Ответ не содержит данных."
                    else:
                        answer = f"Ошибка Local API: {response.status_code} - {response.text}"
                except Exception as e:
                    answer = f"Не удалось получить ответ от локальной модели: {str(e)}"
            else:
                response = requests.post(
                    OLLAMA_API_URL,
                    json={
                        "model": OLLAMA_MODEL,
                        "prompt": prompt,
                        "stream": False,
                        "options": {  # Добавляем параметры для Ollama
                            "temperature": 0.3,
                            "top_p": 0.9,
                            "frequency_penalty": 0.5,
                            "presence_penalty": 0.5
                        }
                    },
                    timeout=30
                )

                if response.status_code == 200:
                    answer = response.json().get("response", "").strip()
                    if not answer:
                        answer = "Ответ пуст."
                else:
                    answer = f"Ошибка Ollama: {response.status_code} - {response.text}"
        except Exception as e:
            answer = f"Не удалось получить ответ от модели. Попробуйте позже. Ошибка: {str(e)}"

        # Очистка
        cleaned = re.sub(r'<think>.*?</think>', '', answer, flags=re.DOTALL | re.IGNORECASE)
        cleaned = re.sub(r'^Ответ:\s*', '', cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r'\n+', '\n', cleaned)
        cleaned = cleaned.strip()

        if not cleaned:
            cleaned = "Я не нашёл информации по вашему запросу."

        # Шутки
        if random.random() < joke_chance:
            joke = random.choice(RAG_JOKES)
            cleaned += f"\n\n{joke}"

        # Кеш
        # global_cache.set(cache_key, cleaned)

        return cleaned
