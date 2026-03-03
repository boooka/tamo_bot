import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from config import BOT_TOKEN, DB_PATH, CHECK_INTERVAL_MINUTES, DEEPL_API_KEY, MASTER_USER
from db.models import init_db
from handlers.auth import router as auth_router
from handlers.schedule import router as schedule_router
from handlers.master import router as master_router
from scheduler.checker import setup_scheduler
from i18n import init_translator

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)


async def main():
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    await init_db()
    logger.info("DB initialized: %s", DB_PATH)

    init_translator(DEEPL_API_KEY)
    if DEEPL_API_KEY:
        logger.info("DeepL translator enabled")
    else:
        logger.warning("DEEPL_API_KEY not set — dynamic content will not be translated")

    if MASTER_USER:
        logger.info("Master user: %s", MASTER_USER)

    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())

    dp.include_router(master_router)   # master first — more specific filters
    dp.include_router(auth_router)
    dp.include_router(schedule_router)

    scheduler = setup_scheduler(bot)
    scheduler.start()
    logger.info("Scheduler started (every %d min)", CHECK_INTERVAL_MINUTES)
    logger.info("Bot started")

    try:
        await dp.start_polling(bot, allowed_updates=["message", "callback_query"])
    finally:
        scheduler.shutdown()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
