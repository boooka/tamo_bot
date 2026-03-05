"""
Background job: polls tamo.lt for all active users every N minutes.
Checks homework, grades, exams, messages — saves new to DB, pushes notifications.
"""

import asyncio
import logging
from datetime import date

from aiogram import Bot
from aiogram.types import Message

from db.queries import (
    get_all_active_users,
    get_message_id,
    get_tasks_for_display,
    increment_messages_sent,
    save_message_id,
    upsert_exams,
    upsert_grades,
    upsert_tamo_messages,
    upsert_tasks,
)
from handlers.keyboards import build_checklist_message
from i18n import t, get_translator
from tamo.session import TamoClient
from utils.logging_decorators import log_remote_call

logger = logging.getLogger(__name__)


async def _tr(text: str, lang: str) -> str:
    return await get_translator().translate(text, lang)


@log_remote_call("telegram")
async def send_message(bot: Bot, chat_id: int, text: str, **kwargs) -> Message | None:
    try:
        parse_mode = kwargs.pop("parse_mode", "HTML")
        sent = await bot.send_message(chat_id, text, parse_mode=parse_mode, **kwargs)
        await save_message_id(chat_id, sent.message_id)
        await increment_messages_sent()
        return sent
    except Exception as e:
        logger.error("Failed to send message to chat_id=%s: %s", chat_id, e)
        return None


async def _notify_new_messages(
    bot: Bot, chat_id: int, new_msgs: list[dict], lang: str
) -> None:
    for m in new_msgs:
        sender = await _tr(m.get("sender") or "", lang)
        body = await _tr((m.get("body") or "")[:300], lang)
        text = t(lang, "new_message_notify", sender=sender, text=body)
        await send_message(bot, chat_id, text)


# ── Refresh schedule message (called by scheduler) ─────────────────────────────


async def refresh_schedule_message(
    bot: Bot, chat_id: int, schedule: list[list[dict]], tasks: list[dict], lang: str
) -> None:
    message_id = await get_message_id(chat_id)
    if not message_id:
        return
    today = date.today().strftime("%d.%m.%Y")
    lines = [t(lang, "schedule_title", date=today)]
    day_lessons = schedule[0] if schedule else []
    if day_lessons:
        day_lessons = await get_translator().tr_list(
            day_lessons, ["subject", "teacher"], lang, chat_id
        )
        for i, lesson in enumerate(day_lessons, 1):
            subj = lesson.get("subject_translated") or lesson.get("subject", "")
            lines.append(f"{i}. <b>{subj}</b> {lesson.get('time', '')}")
    due_str = tasks[0].get("due_date") if tasks else None
    tasks = await get_translator().tr_list(
        tasks, ["subject", "text"], lang, chat_id
    )
    hw_text, keyboard = build_checklist_message(tasks, lang, due_str)
    lines.append("\n" + hw_text)
    try:
        await bot.edit_message_text(
            "\n".join(lines),
            chat_id=chat_id,
            message_id=message_id,
            reply_markup=keyboard,
            parse_mode="HTML",
        )
    except Exception:
        pass


async def check_user(bot: Bot, user: dict) -> None:
    chat_id = user["chat_id"]
    lang = user["lang"]
    client = TamoClient(user["tamo_user"], user["tamo_pass"])

    try:
        if not await client.login():
            logger.warning("Login failed for chat_id=%s", chat_id)
            await client.close()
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
            tasks = await get_tasks_for_display(chat_id)
            await refresh_schedule_message(bot, chat_id, schedule, tasks, lang)
            logger.info(
                "Refreshed schedule for chat_id=%s (%d new tasks)",
                chat_id,
                len(new_tasks),
            )

    except Exception as e:
        logger.error("Error checking user chat_id=%s: %s", chat_id, e)
    finally:
        await client.close()


async def check_all_users(bot: Bot) -> None:
    all_users = await get_all_active_users()
    users = [u for u in all_users if not u.get("silent")]
    if not users:
        return
    logger.info("Scheduler: checking %d users", len(users))
    for user in users:
        await check_user(bot, user)
        await asyncio.sleep(2)  # polite delay between users
