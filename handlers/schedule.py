"""
All data display handlers: schedule, homework, diary, exams, lessons, messages.
Includes checkbox callbacks and message editing.
"""
from datetime import date
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command

from db.queries import (
    get_user, get_tasks, toggle_task_done, save_message_id, get_message_id,
    get_grades, get_exams, get_tamo_messages, mark_messages_read,
    increment_messages_sent,
)
from i18n import t, DEEPL_LANG_MAP, get_translator
from tamo.session import TamoClient

router = Router()


def _deepl_code(lang: str) -> str:
    return DEEPL_LANG_MAP.get(lang, "EN-GB")


def _tr(text: str, lang: str) -> str:
    return get_translator().translate(text, _deepl_code(lang))


def _tr_batch(texts: list[str], lang: str) -> list[str]:
    return get_translator().translate_batch(texts, _deepl_code(lang))


# ── Homework keyboard & message ────────────────────────────────────────────────

def _homework_keyboard(tasks: list[dict]) -> InlineKeyboardMarkup:
    buttons = []
    for task in tasks:
        icon = "✅" if task["done"] else "☐"
        label = f"{icon} {task['subject']}: {task['text'][:35]}"
        buttons.append([InlineKeyboardButton(text=label, callback_data=f"toggle:{task['id']}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def _homework_text(tasks: list[dict], lang: str) -> str:
    lines = [t(lang, "homework_title")]
    if not tasks:
        lines.append(t(lang, "no_homework"))
        return "\n".join(lines)
    for task in tasks:
        icon = "✅" if task["done"] else "☐"
        due = f" (📅 {task['due_date']})" if task.get("due_date") else ""
        subj = _tr(task["subject"], lang)
        text = _tr(task["text"], lang)
        lines.append(f"\n{icon} <b>{subj}</b>{due}\n   {text}")
    return "\n".join(lines)


# ── Schedule ───────────────────────────────────────────────────────────────────

@router.message(F.text.func(lambda t: "Расписание" in t or "Розклад" in t or "Tvarkaraštis" in t or "Schedule" in t))
@router.message(Command("schedule"))
async def show_schedule(msg: Message, bot: Bot):
    user = await get_user(msg.chat.id)
    if not user:
        await msg.answer(t("ru", "not_subscribed"))
        return
    lang = user["lang"]
    wait = await msg.answer(t(lang, "loading"))

    client = TamoClient(user["tamo_user"], user["tamo_pass"])
    if not await client.login():
        await wait.edit_text(t(lang, "tamo_login_fail"))
        return

    try:
        schedule = await client.get_todays_schedule()
    except NotImplementedError:
        schedule = []
    await client.close()

    today = date.today().strftime("%d.%m.%Y")
    lines = [t(lang, "schedule_title", date=today)]
    if not schedule:
        lines.append(t(lang, "no_schedule"))
    else:
        for i, lesson in enumerate(schedule, 1):
            subj = _tr(lesson.get("subject", ""), lang)
            time_ = lesson.get("time", "")
            teacher = _tr(lesson.get("teacher", ""), lang)
            lines.append(f"\n{i}. <b>{subj}</b> {time_}")
            if teacher:
                lines.append(f"   👤 {teacher}")

    tasks = await get_tasks(msg.chat.id)
    lines.append(f"\n{t(lang, 'homework_title')}")
    if not tasks:
        lines.append(t(lang, "no_homework"))
    else:
        for task in tasks:
            icon = "✅" if task["done"] else "☐"
            subj = _tr(task["subject"], lang)
            lines.append(f"{icon} {subj}: {_tr(task['text'], lang)[:50]}")

    keyboard = _homework_keyboard(tasks)
    sent = await bot.send_message(msg.chat.id, "\n".join(lines), reply_markup=keyboard, parse_mode="HTML")
    await save_message_id(msg.chat.id, sent.message_id)
    await increment_messages_sent()

    try:
        await wait.delete()
    except Exception:
        pass


# ── Homework ───────────────────────────────────────────────────────────────────

@router.message(F.text.func(lambda t: any(w in t for w in ["Домашние", "Домашні", "Namų", "Homework"])))
@router.message(Command("homework"))
async def show_homework(msg: Message, bot: Bot):
    user = await get_user(msg.chat.id)
    if not user:
        await msg.answer(t("ru", "not_subscribed"))
        return
    lang = user["lang"]
    tasks = await get_tasks(msg.chat.id)
    text = _homework_text(tasks, lang)
    keyboard = _homework_keyboard(tasks)
    sent = await bot.send_message(msg.chat.id, text, reply_markup=keyboard, parse_mode="HTML")
    await save_message_id(msg.chat.id, sent.message_id)
    await increment_messages_sent()


# ── Checkbox toggle ────────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("toggle:"))
async def toggle_task(callback: CallbackQuery):
    task_id = int(callback.data.split(":")[1])
    await toggle_task_done(task_id)
    user = await get_user(callback.message.chat.id)
    if not user:
        await callback.answer()
        return
    lang = user["lang"]
    tasks = await get_tasks(callback.message.chat.id)
    text = _homework_text(tasks, lang)
    keyboard = _homework_keyboard(tasks)
    try:
        await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    except Exception:
        pass
    await callback.answer()


# ── Diary (grades) ─────────────────────────────────────────────────────────────

@router.message(F.text.func(lambda t: any(w in t for w in ["Дневник", "Щоденник", "Dienynas", "Diary"])))
@router.message(Command("diary"))
async def show_diary(msg: Message):
    user = await get_user(msg.chat.id)
    if not user:
        await msg.answer(t("ru", "not_subscribed"))
        return
    lang = user["lang"]
    grades = await get_grades(msg.chat.id)
    lines = [t(lang, "diary_title")]
    if not grades:
        lines.append(t(lang, "no_data"))
    else:
        current_subject = None
        for g in grades:
            subj = _tr(g["subject"], lang)
            if subj != current_subject:
                lines.append(f"\n<b>{subj}</b>")
                current_subject = subj
            desc = _tr(g.get("description") or "", lang)
            date_str = f" ({g['grade_date']})" if g.get("grade_date") else ""
            lines.append(f"  🔢 <b>{g['grade']}</b>{date_str}" + (f" — {desc}" if desc else ""))
    await msg.answer("\n".join(lines), parse_mode="HTML")
    await increment_messages_sent()


# ── Exams ──────────────────────────────────────────────────────────────────────

@router.message(F.text.func(lambda t: any(w in t for w in ["Контрольные", "Контрольні", "Atsiskaitymai", "Exams"])))
@router.message(Command("exams"))
async def show_exams(msg: Message):
    user = await get_user(msg.chat.id)
    if not user:
        await msg.answer(t("ru", "not_subscribed"))
        return
    lang = user["lang"]
    exams = await get_exams(msg.chat.id)
    lines = [t(lang, "exams_title")]
    if not exams:
        lines.append(t(lang, "no_exams"))
    else:
        for exam in exams:
            subj = _tr(exam["subject"], lang)
            date_str = f"📅 {exam['exam_date']}" if exam.get("exam_date") else "📅 ?"
            desc = _tr(exam.get("description") or "", lang)
            lines.append(f"\n📝 <b>{subj}</b> — {date_str}")
            if desc:
                lines.append(f"   {desc}")
    await msg.answer("\n".join(lines), parse_mode="HTML")
    await increment_messages_sent()


# ── Lessons ────────────────────────────────────────────────────────────────────

@router.message(F.text.func(lambda t: any(w in t for w in ["Уроки", "Pamokos", "Lessons"])))
@router.message(Command("lessons"))
async def show_lessons(msg: Message):
    user = await get_user(msg.chat.id)
    if not user:
        await msg.answer(t("ru", "not_subscribed"))
        return
    lang = user["lang"]
    wait = await msg.answer(t(lang, "loading"))

    client = TamoClient(user["tamo_user"], user["tamo_pass"])
    if not await client.login():
        await wait.edit_text(t(lang, "tamo_login_fail"))
        return
    try:
        lessons = await client.get_lessons()
    except NotImplementedError:
        lessons = []
    await client.close()

    lines = [t(lang, "lessons_title")]
    if not lessons:
        lines.append(t(lang, "no_lessons"))
    else:
        for lesson in lessons:
            subj = _tr(lesson.get("subject", ""), lang)
            time_ = lesson.get("time", "")
            topic = _tr(lesson.get("topic", ""), lang)
            lines.append(f"\n🏫 <b>{subj}</b> {time_}")
            if topic:
                lines.append(f"   📖 {topic}")

    await wait.edit_text("\n".join(lines), parse_mode="HTML")
    await increment_messages_sent()


# ── Messages ───────────────────────────────────────────────────────────────────

@router.message(F.text.func(lambda t: any(w in t for w in ["Сообщения", "Повідомлення", "Žinutės", "Messages"])))
@router.message(Command("messages"))
async def show_messages(msg: Message):
    user = await get_user(msg.chat.id)
    if not user:
        await msg.answer(t("ru", "not_subscribed"))
        return
    lang = user["lang"]
    messages = await get_tamo_messages(msg.chat.id)
    await mark_messages_read(msg.chat.id)

    lines = [t(lang, "messages_title")]
    if not messages:
        lines.append(t(lang, "no_messages"))
    else:
        for m in messages:
            sender = _tr(m["sender"], lang)
            subject = _tr(m.get("subject") or "", lang)
            body = _tr(m["body"], lang)
            read_icon = "📭" if m["is_read"] else "📬"
            date_str = f" ({m['sent_at']})" if m.get("sent_at") else ""
            lines.append(f"\n{read_icon} <b>{sender}</b>{date_str}")
            if subject:
                lines.append(f"   📌 {subject}")
            lines.append(f"   {body[:200]}")

    await msg.answer("\n".join(lines), parse_mode="HTML")
    await increment_messages_sent()


# ── Refresh schedule message (called by scheduler) ─────────────────────────────

async def refresh_schedule_message(bot: Bot, chat_id: int, schedule: list[dict], tasks: list[dict], lang: str) -> None:
    message_id = await get_message_id(chat_id)
    if not message_id:
        return
    today = date.today().strftime("%d.%m.%Y")
    lines = [t(lang, "schedule_title", date=today)]
    for i, lesson in enumerate(schedule[0], 1):
        subj = _tr(lesson.get("subject", ""), lang)
        lines.append(f"{i}. <b>{subj}</b> {lesson.get('time', '')}")
    lines.append(f"\n{t(lang, 'homework_title')}")
    if not tasks:
        lines.append(t(lang, "no_homework"))
    else:
        for task in tasks:
            icon = "✅" if task["done"] else "☐"
            subj = _tr(task["subject"], lang)
            lines.append(f"{icon} {subj}: {_tr(task['text'], lang)[:50]}")
    keyboard = _homework_keyboard(tasks)
    try:
        await bot.edit_message_text(
            "\n".join(lines), chat_id=chat_id, message_id=message_id,
            reply_markup=keyboard, parse_mode="HTML"
        )
    except Exception:
        pass
