"""
Background scheduler job.
Every CHECK_INTERVAL_MINUTES minutes:
  1. Fetch all active users
  2. For each user: login → get homework → compare with DB
  3. If new tasks found: upsert → edit_message
"""
import asyncio
import logging

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from config import CHECK_INTERVAL_MINUTES
from db.queries import get_all_active_users, upsert_tasks, get_tasks
from tamo.session import TamoClient
from handlers.schedule import refresh_schedule_message

logger = logging.getLogger(__name__)


async def check_user(bot: Bot, user: dict) -> None:
    chat_id = user["chat_id"]
    client = TamoClient(user["tamo_user"], user["tamo_pass"])

    try:
        logged_in = await client.login()
        if not logged_in:
            logger.warning("Failed to login for chat_id=%s", chat_id)
            return

        try:
            homework = await client.get_homework()
            schedule = await client.get_todays_schedule()
        except NotImplementedError:
            # TODO: remove after TamoAPI integration
            homework, schedule = [], []

        has_new = await upsert_tasks(chat_id, homework)

        if has_new:
            tasks = await get_tasks(chat_id)
            await refresh_schedule_message(bot, chat_id, schedule, tasks)
            logger.info("Updated schedule for chat_id=%s (%d new tasks)", chat_id, len(homework))

    except Exception as e:
        logger.error("Error checking user chat_id=%s: %s", chat_id, e)
    finally:
        await client.close()


async def check_all_users(bot: Bot) -> None:
    users = await get_all_active_users()
    if not users:
        return
    logger.info("Checking %d users...", len(users))
    # run users sequentially to avoid hammering tamo servers
    for user in users:
        await check_user(bot, user)
        await asyncio.sleep(2)  # polite delay between users


def setup_scheduler(bot: Bot) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        check_all_users,
        trigger="interval",
        minutes=CHECK_INTERVAL_MINUTES,
        kwargs={"bot": bot},
        id="tamo_checker",
        replace_existing=True,
    )
    return scheduler
