# config.py
import os

# Telegram
TELEGRAM_TOKEN = ""

# Файлы и пути
INPUT_FILE = "murmansk_pages"
CHROMA_DIR = "chroma_db_single"

# Ollama
OLLAMA_API_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "qwen3:8b"


USE_LOCAL_API = True  # Переключи на True, чтобы использовать
LOCAL_API_BASE = "http://localhost:3264/api"
LOCAL_API_MODEL = "qwen-max-latest"  # или "qwen-max", "qwen3-plus" и т.д.
LOCAL_API_URL = "http://194.48.141.20:3264"  # Пример удаленного прокси
LOCAL_DEFAULT_MODEL = "gemini-2.5-flash-lite"
PLACES_DB = "places_geo_yandex.json" #геолкаци

# RAG
CHUNK_SIZE = 512
OVERLAP = 50
TOP_K = 3
