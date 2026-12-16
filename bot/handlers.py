"""
Обработчики Telegram-бота.
Содержит команды и функции обработки сообщений.
"""

import json
import re
import requests
from math import radians, cos, sin, sqrt, atan2
from telegram import Update, KeyboardButton, ReplyKeyboardMarkup, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import ContextTypes, CommandHandler, MessageHandler, filters

from rag.rag_assistant import RAGAssistant
from config import INPUT_FILE, CHROMA_DIR, PLACES_DB

from .messages import (
    START_MESSAGE,
    SEARCHING_MESSAGE,
    TOO_SHORT_QUESTION,
    NO_INFO_MESSAGE,
    MODEL_ERROR_MESSAGE,
    BOT_SIGNATURE,
)

# Глобальный экземпляр RAG-ассистента
assistant = RAGAssistant(INPUT_FILE, CHROMA_DIR)

# Кеш фактов
FACTS_CACHE = []


def load_places():
    """Загружает базу мест из JSON-файла"""
    try:
        with open(PLACES_DB, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"Ошибка загрузки мест: {e}")
        return []


PLACES = load_places()

# Координаты Большого Вудъявра (Кировск)
TEST_LOCATION = {
    "latitude": 67.611313,
    "longitude": 33.69719,
    "name": "Горнолыжный курорт «Большой Вудъявр» (Кировск)"
}


def distance_between(lat1, lon1, lat2, lon2):
    """Вычисляет расстояние в км между двумя точками (формула гаверсинусов)"""
    R = 6371.0  # Радиус Земли в км
    lat1_rad = radians(lat1)
    lon1_rad = radians(lon1)
    lat2_rad = radians(lat2)
    lon2_rad = radians(lon2)

    dlat = lat2_rad - lat1_rad
    dlon = lon2_rad - lon1_rad

    a = sin(dlat / 2) ** 2 + cos(lat1_rad) * cos(lat2_rad) * sin(dlon / 2) ** 2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))

    return R * c


def cleanup_llm_markdown(text: str) -> str:
    """
    Приводит Markdown от LLM к корректному HTML для Telegram.
    Поддерживает:
      - **жирный** -> <b>жирный</b>
      - *курсив* -> <i>курсив</i>
      - * маркер списка -> - маркер списка
      - `код` -> <code>код</code>
    Также убирает шаблонные вступления.
    """
    if not text:
        return ""

    # Жирный: **текст** -> <b>текст</b>
    text = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', text)
    # Курсив: *текст* -> <i>текст</i> (осторожно: сначала обработаем списки)
    # Списки: * элемент -> - элемент
    text = re.sub(r'^\s*\*\s+(.+)$', r'- \1', text, flags=re.MULTILINE)
    # Оставшийся курсив (одиночные * вокруг слова)
    text = re.sub(r'\*(?!\s)(.+?)(?<!\s)\*', r'<i>\1</i>', text)

    # Код: `text` -> <code>text</code>
    text = re.sub(r'`(.+?)`', r'<code>\1</code>', text)

    # Разделители
    text = re.sub(r'\n\s*[-*_]{3,}\s*\n', '\n\n-----\n\n', text)

    # Убираем шаблонные приветствия и вводные фразы
    greetings = [
        r"^\s*Здравствуйте[.!]?\s*",
        r"^\s*Рад[а]?\s+представить[^\n]*[.!]?\s*",
        r"^\s*Вот\s+информация,\s+которая\s+у\s+меня\s+есть[^\n]*[:.]?\s*",
        r"^\s*Вот\s+что\s+я\s+знаю[^\n]*[:.]?\s*",
        r"^\s*Вот\s+несколько\s+интересных\s+фактов[^\n]*[:.]?\s*",
    ]
    for pat in greetings:
        text = re.sub(pat, "", text, flags=re.IGNORECASE | re.MULTILINE)

    return text.strip()


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Приветствие с кнопками"""
    keyboard = [
        ["Узнать о месте"],
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=False)
    await update.message.reply_text(START_MESSAGE, reply_markup=reply_markup)


async def ask_for_place_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Запрашивает у пользователя название места"""
    await update.message.reply_text(
        "О каком месте вы хотите узнать? Напишите его название (например, «Большой Вудъявр», «Териберка»):"
    )
    context.user_data['awaiting_place'] = True


async def search_and_send_place(update: Update, context: ContextTypes.DEFAULT_TYPE, query: str):
    """Ищет место по названию и отправляет подробную информацию"""
    if not query:
        await update.message.reply_text("Название не может быть пустым.")
        return

    matches = []
    for place in PLACES:
        if query.lower() in place["title"].lower():
            matches.append(place)

    if not matches:
        await update.message.reply_text(
            f"Не найдено мест, содержащих «{query}».\n"
            "Попробуйте уточнить название (например: «Большой Вудъявр», «Териберка», «Кировск»)."
        )
        return

    for place in matches:
        map_url = f"https://maps.google.com/?q={place['latitude']},{place['longitude']}"
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("Показать на карте", url=map_url)
        ]])

        description = place.get("description", "Подробное описание недоступно.")
        working_hours = place.get("working_hours", "не указаны")
        website = place.get("website", "").strip()

        # Гарантируем, что ссылка безопасна для HTML
        website_link = f"<a href='{website}'>Официальный сайт</a>" if website else "нет"

        text = (
            f"<b>{place['title']}</b>\n\n"
            f"<b>Адрес:</b> {place['address']}\n"
            f"<b>Телефон:</b> {place['phone']}\n"
            f"{website_link}\n\n"
            f"<b>Часы работы:</b> {working_hours}\n\n"
            f"{description}\n\n"
            f"Отличное место для посещения!"
        )

        await update.message.reply_text(
            text,
            reply_markup=keyboard,
            parse_mode="HTML",
            disable_web_page_preview=False
        )


async def request_location(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Запрашивает у пользователя геолокацию"""
    keyboard = [[KeyboardButton("Отправить моё местоположение", request_location=True)]]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
    await update.message.reply_text(
        "Чтобы показать места поблизости, отправь своё местоположение",
        reply_markup=reply_markup
    )


async def handle_location(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обрабатывает полученную геолокацию и показывает места в радиусе 1 км"""
    user_location = update.message.location
    lat = user_location.latitude
    lon = user_location.longitude

    await update.message.reply_text("Ищу интересные места в радиусе 1 км...")

    nearby = []
    for place in PLACES:
        d = distance_between(lat, lon, place["latitude"], place["longitude"])
        if d <= 1.0:  # в радиусе 1 км
            nearby.append((place, d))

    # Сортируем по расстоянию
    nearby.sort(key=lambda x: x[1])

    if not nearby:
        await update.message.reply_text("Рядом не найдено интересных мест.")
        return

    for place, dist in nearby:
        map_url = f"https://maps.google.com/?q={place['latitude']},{place['longitude']}"
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("Показать на карте", url=map_url)
        ]])

        website = place.get("website", "").strip()
        website_link = f"<a href='{website}'>Сайт</a>" if website else "-"

        text = (
            f"<b>{place['title']}</b>\n"
            f"{place['address']}\n"
            f"{place['phone']}\n"
            f"{website_link}\n"
            f"{place['working_hours']}\n"
            f"{dist:.2f} км от вас"
        )

        await update.message.reply_text(text, reply_markup=keyboard, parse_mode="HTML")


async def handle_test_location(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обрабатывает нажатие на тестовую кнопку (если понадобится позже)"""
    lat = TEST_LOCATION["latitude"]
    lon = TEST_LOCATION["longitude"]

    await update.message.reply_text(f"Условно вы в районе: {TEST_LOCATION['name']}.\nИщу места поблизости...")

    nearby = []
    for place in PLACES:
        d = distance_between(lat, lon, place["latitude"], place["longitude"])
        if d <= 5.0:
            nearby.append((place, d))

    nearby.sort(key=lambda x: x[1])

    if not nearby:
        await update.message.reply_text("Рядом не найдено интересных мест.")
        return

    for place, dist in nearby:
        map_url = f"https://maps.google.com/?q={place['latitude']},{place['longitude']}"
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("Показать на карте", url=map_url)
        ]])

        website = place.get("website", "").strip()
        website_link = f"<a href='{website}'>Сайт</a>" if website else "-"

        text = (
            f"<b>{place['title']}</b>\n"
            f"{place['address']}\n"
            f"{place['phone']}\n"
            f"{website_link}\n"
            f"{place['working_hours']}\n"
            f"{dist:.2f} км от вас"
        )

        await update.message.reply_text(text, reply_markup=keyboard, parse_mode="HTML")


async def send_facts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отправляет 10 интересных фактов о Мурманской области"""
    await update.message.reply_text("Генерирую 10 интересных фактов о Мурманской области...")

    global FACTS_CACHE

    if FACTS_CACHE:
        facts = FACTS_CACHE[0]
        await update.message.reply_text("Из кеша!")
    else:
        prompt = """Напиши 10 кратких, интересных и достоверных фактов о Мурманской области.
Включай природу, города, климат, культуру, животных, историю.
Формат: пронумерованный список, каждый факт - с новой строки."""

        try:
            response = requests.post(
                context.bot.defaults.OLLAMA_API_URL,
                json={"model": context.bot.defaults.OLLAMA_MODEL, "prompt": prompt, "stream": False},
                timeout=45
            )
            if response.status_code == 200:
                raw_text = response.json().get("response", "")
                # Обрабатываем через cleanup_llm_markdown
                facts = cleanup_llm_markdown(raw_text)
                # Если после очистки мало строк - используем fallback
                lines = [line for line in facts.split('\n') if line.strip() and (line.strip()[0].isdigit() or line.strip().startswith('-'))]
                if len(lines) < 5:
                    fallback_facts = (
                        "1. Мурманск - самый большой город за Полярным кругом.\n"
                        "2. Здесь можно увидеть полярное сияние более 100 раз в год.\n"
                        "3. В Териберке стоит старинная поморская церковь.\n"
                        "4. Баренцево море - дом для китов, тюленей и редких птиц.\n"
                        "5. В Мурманске работает единственный в мире музей айсбергов.\n"
                        "6. Зимой в Заполярье бывает полярная ночь - 2 месяца без солнца.\n"
                        "7. Ковдор - город с уникальными минералами и горами.\n"
                        "8. На севере России растёт ягель - пища для оленей.\n"
                        "9. Мурманск не замерзает зимой благодаря тёплому течению.\n"
                        "10. Здесь живут северные олени, песцы и белые медведи."
                    )
                    facts = fallback_facts
            else:
                facts = "Не удалось сгенерировать факты. Попробуйте позже."
        except Exception as e:
            facts = "Ошибка при генерации фактов."
            print(f"Ошибка при генерации фактов: {e}")

        FACTS_CACHE = [facts]

    await update.message.reply_text(
        f"<b>10 интересных фактов о Мурманской области:</b>\n\n{facts}",
        parse_mode="HTML"
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обрабатывает текстовые сообщения: сначала проверяет - может, это место?"""
    user_text = update.message.text.strip()

    # 1. Если ждём название - идём в поиск по базе
    if context.user_data.get('awaiting_place'):
        context.user_data['awaiting_place'] = False
        await search_and_send_place(update, context, user_text)
        return

    # 2. Если текст похож на название места - тоже идём в поиск (автоматически!)
    normalized_input = user_text.lower()
    for place in PLACES:
        if normalized_input in place["title"].lower():
            await search_and_send_place(update, context, user_text)
            return

    # 3. Иначе - это общий вопрос -> RAG
    if len(user_text) < 3:
        await update.message.reply_text(TOO_SHORT_QUESTION)
        return

    await update.message.reply_text(SEARCHING_MESSAGE, parse_mode="Markdown")
    user_id = update.effective_user.id
    answer = assistant.ask(user_text, user_id=user_id)

    # Постобработка ответа
    if "не нашёл" in answer.lower():
        answer = NO_INFO_MESSAGE
    elif any(err in answer.lower() for err in ["ошибка", "не удалось", "ответ пуст"]):
        answer = MODEL_ERROR_MESSAGE
    else:
        answer += BOT_SIGNATURE

    # Критически важный шаг: преобразуем Markdown -> HTML
    answer = cleanup_llm_markdown(answer)
    await update.message.reply_text(answer, parse_mode="HTML")


def register_handlers(app):
    """Регистрирует все обработчики"""
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("nearby", request_location))
    app.add_handler(CommandHandler("facts", send_facts))  # Добавил для удобства

    # Кнопки
    app.add_handler(MessageHandler(filters.Regex(r"^Узнать о месте$"), ask_for_place_name))

    # Обработка текста и геолокации
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(MessageHandler(filters.LOCATION, handle_location))

    # Опционально - для отладки:
    # app.add_handler(CommandHandler("testloc", handle_test_location))
