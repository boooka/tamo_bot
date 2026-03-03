"""
Background job: polls tamo.lt for all active users every N minutes.
Checks homework, grades, exams, messages — saves new to DB, pushes notifications.
"""
import asyncio
import logging

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from config import CHECK_INTERVAL_MINUTES
from db.queries import (
    get_all_active_users, upsert_tasks, upsert_grades, upsert_exams,
    upsert_tamo_messages, get_tasks, increment_messages_sent,
)
from i18n import t, get_translator, DEEPL_LANG_MAP
from tamo.session import TamoClient
from handlers.schedule import refresh_schedule_message

logger = logging.getLogger(__name__)


def _tr(text: str, lang: str) -> str:
    return get_translator().translate(text, DEEPL_LANG_MAP.get(lang, "EN-GB"))


async def _notify_new_messages(bot: Bot, chat_id: int, new_msgs: list[dict], lang: str) -> None:
    for m in new_msgs:
        sender = _tr(m["sender"], lang)
        body = _tr(m["body"][:300], lang)
        text = t(lang, "new_message_notify", sender=sender, text=body)
        try:
            await bot.send_message(chat_id, text, parse_mode="HTML")
            await increment_messages_sent()
        except Exception as e:
            logger.error("Failed to notify chat_id=%s: %s", chat_id, e)


async def check_user(bot: Bot, user: dict) -> None:
    chat_id = user["chat_id"]
    lang = user["lang"]
    client = TamoClient(user["tamo_user"], user["tamo_pass"])

    try:
        if not await client.login():
            logger.warning("Login failed for chat_id=%s", chat_id)
            return

        # --- Homework ---
        try:
            homework = await client.get_homework()
            new_tasks = await upsert_tasks(chat_id, homework)
        except NotImplementedError:
            homework, new_tasks = [], []

        # --- Grades ---
        try:
            grades = await client.get_grades()
            await upsert_grades(chat_id, grades)
        except NotImplementedError:
            pass

        # --- Exams ---
        try:
            exams = await client.get_exams()
            await upsert_exams(chat_id, exams)
        except NotImplementedError:
            pass

        # --- Messages (push notify if new) ---
        try:
            messages = await client.get_messages()
            new_msgs = await upsert_tamo_messages(chat_id, messages)
            if new_msgs:
                await _notify_new_messages(bot, chat_id, new_msgs, lang)
        except NotImplementedError:
            pass

        # --- Refresh schedule message if homework changed ---
        if new_tasks:
            try:
                schedule = await client.get_todays_schedule()
            except NotImplementedError:
                schedule = []
            tasks = await get_tasks(chat_id)
            await refresh_schedule_message(bot, chat_id, schedule, tasks, lang)
            logger.info("Refreshed schedule for chat_id=%s (%d new tasks)", chat_id, len(new_tasks))

    except Exception as e:
        logger.error("Error checking user chat_id=%s: %s", chat_id, e)
    finally:
        await client.close()


async def check_all_users(bot: Bot) -> None:
    users = await get_all_active_users()
    if not users:
        return
    logger.info("Scheduler: checking %d users", len(users))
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
