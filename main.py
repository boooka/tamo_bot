import asyncio
import logging
import os

from aiogram import Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from sqlalchemy import NullPool
from sqlalchemy.ext.asyncio import (
    create_async_engine,
)

from config import (
    DB_PATH,
    CHECK_INTERVAL_MINUTES,
    DEEPL_API_KEY,
    MASTER_USER,
    SQLALCHEMY_URL,
)
from db.models import Base, init_db
from handlers.auth import router as auth_router
from handlers.schedule import (
    router as schedule_router,
    setup_messenger,
    setup_scheduler,
)
from handlers.master import router as master_router
from i18n import get_translator, init_translator
from utils.auto_delete import AutoDeleteMiddleware

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)

_DDL = "BEGIN;"


engine = create_async_engine(SQLALCHEMY_URL, poolclass=NullPool)


async def create_db_and_tables():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def main():
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)

    await init_db()
    logger.info("DB initialized: %s", DB_PATH)

    init_translator(DEEPL_API_KEY)
    if DEEPL_API_KEY:
        test_text = await get_translator().translate("Technologijos", "ru")
        logger.info("DeepL translator enabled: %s", test_text)
    else:
        logger.warning("DEEPL_API_KEY not set — dynamic content will not be translated")

    if MASTER_USER:
        logger.info("Master user: %s", MASTER_USER)

    dp = Dispatcher(storage=MemoryStorage())
    dp.message.outer_middleware(AutoDeleteMiddleware())
    dp.callback_query.outer_middleware(AutoDeleteMiddleware())

    dp.include_router(master_router)  # master first — more specific filters
    dp.include_router(auth_router)
    dp.include_router(schedule_router)
    bot = await setup_messenger(dp)
    if not bot:
        logger.error("Failed to setup messenger")
        return

    try:
        scheduler = setup_scheduler(bot)
        scheduler.start()
        logger.info("Scheduler started (every %d min)", CHECK_INTERVAL_MINUTES)
        logger.info("Bot started")
    finally:
        scheduler.shutdown()
        await bot.session.close()
        logger.info("Scheduler & Bot stopped")


if __name__ == "__main__":
    asyncio.run(main())
