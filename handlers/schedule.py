"""
Handlers for showing today's schedule and toggling task checkboxes.
"""
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command

from db.queries import get_user, get_tasks, toggle_task_done, save_message_id, get_message_id
from tamo.session import TamoClient

router = Router()


# ── Keyboard builder ──────────────────────────────────────────────────────────

def build_schedule_keyboard(tasks: list[dict]) -> InlineKeyboardMarkup:
    """Build inline keyboard: one button per task with done/undone toggle."""
    buttons = []
    for task in tasks:
        icon = "✅" if task["done"] else "☐"
        label = f"{icon} {task['subject']}: {task['text'][:40]}"
        buttons.append([
            InlineKeyboardButton(
                text=label,
                callback_data=f"toggle:{task['id']}",
            )
        ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def build_schedule_text(schedule: list[dict], tasks: list[dict]) -> str:
    """Build the full message text with lessons and tasks."""
    from datetime import date
    today = date.today().strftime("%d.%m.%Y")
    lines = [f"📅 <b>Расписание на {today}</b>\n"]

    if schedule:
        print(schedule[0])
        for i, lesson in enumerate(schedule[0], 1):
            lines.append(f"{i}. <b>{lesson['subject']}</b> {lesson.get('time', '')}")
    else:
        lines.append("Уроков на сегодня не найдено.")

    lines.append("")
    lines.append("📝 <b>Домашние задания:</b>")

    if tasks:
        for task in tasks:
            icon = "✅" if task["done"] else "☐"
            due = f" (до {task['due_date']})" if task.get("due_date") else ""
            lines.append(f"{icon} <b>{task['subject']}</b> — {task['text']}{due}")
    else:
        lines.append("Нет активных заданий.")

    return "\n".join(lines)


# ── Show schedule ─────────────────────────────────────────────────────────────

@router.message(Command("schedule"))
@router.message(F.text == "📋 Расписание сегодня")
async def show_schedule(msg: Message, bot: Bot):
    user = await get_user(msg.chat.id)
    if not user:
        await msg.answer("Сначала подпишитесь: /sub")
        return

    wait_msg = await msg.answer("⏳ Загружаю расписание...")

    client = TamoClient(user["tamo_user"], user["tamo_pass"], timeout=2)
    logged_in = await client.login()

    if not logged_in:
        await wait_msg.edit_text("❌ Не удалось войти в tamo.lt. Попробуйте переподписаться (/sub).")
        return

    try:
        schedule = await client.get_todays_schedule()
    except NotImplementedError:
        schedule = []  # TODO: remove after TamoAPI integration

    await client.close()

    tasks = await get_tasks(msg.chat.id)
    text = build_schedule_text(schedule, tasks)
    keyboard = build_schedule_keyboard(tasks)

    sent = await bot.send_message(msg.chat.id, text, reply_markup=keyboard, parse_mode="HTML")
    await save_message_id(msg.chat.id, sent.message_id)

    try:
        await wait_msg.delete()
    except Exception:
        pass


# ── Toggle task done ──────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("toggle:"))
async def toggle_task(callback: CallbackQuery, bot: Bot):
    task_id = int(callback.data.split(":")[1])
    await toggle_task_done(task_id)

    user = await get_user(callback.message.chat.id)
    if not user:
        await callback.answer("Ошибка: пользователь не найден.")
        return

    tasks = await get_tasks(callback.message.chat.id)

    # rebuild keyboard with updated done status
    keyboard = build_schedule_keyboard(tasks)
    await callback.message.edit_reply_markup(reply_markup=keyboard)
    await callback.answer()


# ── Utility: edit existing schedule message (called by scheduler) ─────────────

async def refresh_schedule_message(bot: Bot, chat_id: int, schedule: list[dict], tasks: list[dict]) -> None:
    """Edit the pinned schedule message in-place. Called from scheduler."""
    message_id = await get_message_id(chat_id)
    if not message_id:
        return

    text = build_schedule_text(schedule, tasks)
    keyboard = build_schedule_keyboard(tasks)

    try:
        await bot.edit_message_text(
            text=text,
            chat_id=chat_id,
            message_id=message_id,
            reply_markup=keyboard,
            parse_mode="HTML",
        )
    except Exception:
        # message may have been deleted by user — ignore
        pass
