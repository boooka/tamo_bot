"""
Entry point. Run with:
    python main.py
"""
import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from config import BOT_TOKEN, DB_PATH, CHECK_INTERVAL_MINUTES
from db.models import init_db
from handlers.auth import router as auth_router
from handlers.schedule import router as schedule_router
from scheduler.checker import setup_scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def main():
    # ensure data directory exists (needed for Docker volume on first run)
    db_dir = os.path.dirname(os.path.abspath(DB_PATH))
    os.makedirs(db_dir, exist_ok=True)

    await init_db()
    logger.info("Database initialized at %s", DB_PATH)

    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())

    dp.include_router(auth_router)
    dp.include_router(schedule_router)

    scheduler = setup_scheduler(bot)
    scheduler.start()
    logger.info("Scheduler started (interval: every %d min)", CHECK_INTERVAL_MINUTES)

    logger.info("Bot started")
    try:
        await dp.start_polling(bot, allowed_updates=["message", "callback_query"])
    finally:
        scheduler.shutdown()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
