import asyncio
import logging
import sys
import os
from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties

# Добавляем пути для импортов
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database.db_manager import init_db
from handlers.core_handlers import router as core_router

# --- КОНФИГУРАЦИЯ ---
# Вставьте сюда токен от @BotFather
BOT_TOKEN = "ВАШ_ТОКЕН_ЗДЕСЬ"

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

async def main():
    # Инициализация базы данных
    await init_db()
    logger.info("База данных инициализирована.")

    # Создание бота и диспетчера
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()

    # Регистрация роутеров (модулей с командами)
    dp.include_router(core_router)

    logger.info("Бот запущен... Нажмите Ctrl+C для остановки.")
    
    # Запуск процесса поллинга (получения обновлений)
    try:
        await dp.start_polling(bot)
    except KeyboardInterrupt:
        logger.info("Бот остановлен пользователем.")
    finally:
        await bot.session.close()
        logger.info("Сессия бота закрыта.")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except Exception as e:
        logging.error(f"Критическая ошибка: {e}")
