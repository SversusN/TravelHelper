# main.py
import asyncio
import nest_asyncio
import logging
from config import TELEGRAM_TOKEN
from bot.bot import create_bot
from bot.handlers import register_handlers, assistant
from telegram import BotCommand


nest_asyncio.apply()

logging.basicConfig(level=logging.INFO)

async def main():
    print("Инициализация RAG-системы...")
    assistant.initialize()
    print("RAG-система готова")

    print("Запуск Telegram-бота...")
    app = create_bot(TELEGRAM_TOKEN)
    register_handlers(app)
    async def set_bot_commands(app):
        commands = [
            BotCommand("start", "Перезапустить бота"),
        ]
        await app.bot.set_my_commands(commands)
    await set_bot_commands(app)
    # Запускаем polling
    await app.run_polling()

if __name__ == "__main__":
    asyncio.run(main())
