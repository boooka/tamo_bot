"""
All data display handlers: schedule, homework, diary, exams, lessons, messages.
Includes checkbox callbacks and message editing.
"""

from collections import defaultdict
from datetime import date, datetime, timedelta
import logging
from aiogram import Router, F, Bot
from aiogram import Dispatcher
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from config import BOT_TOKEN, CHECK_INTERVAL_MINUTES, BUSINESS_CONNECTION_ID
from handlers.auth import (
    main_menu,
    more_menu,
    reference_menu,
    settings_menu,
    unsubscribed_menu,
)
from handlers.keyboards import build_checklist_message, build_input_checklist
from handlers.master import master_submenu
from db.queries import (
    get_user,
    get_tasks,
    get_tasks_for_display,
    get_task_due_date_bounds,
    toggle_task_done,
    save_message_id,
    get_grades,
    upsert_grades,
    get_exams,
    get_tamo_messages,
    mark_messages_read,
    increment_messages_sent,
)
from i18n import t, LANG_NAMES, get_translator, get_subject_emoji
from scheduler.checker import check_all_users
from tamo.session import TamoClient
from utils.auto_delete import schedule_auto_delete
from utils.logging_decorators import log_remote_call

router = Router()

logger = logging.getLogger(__name__)


async def setup_messenger(dp: Dispatcher) -> Bot | None:
    bot = Bot(token=BOT_TOKEN)
    try:
        await dp.start_polling(bot, allowed_updates=["message", "callback_query"])
        return bot
    finally:
        await bot.session.close()


@log_remote_call("telegram")
async def send_message(bot: Bot, msg, text: str, **extra):
    parse_mode = extra.pop("parse_mode", "HTML")
    sent = await bot.send_message(msg.chat.id, text, parse_mode=parse_mode, **extra)
    await save_message_id(msg.chat.id, sent.message_id)
    await increment_messages_sent()
    return sent


# ── Homework text ─────────────────────────────────────────────────────────────


async def _tr(text: str, lang: str) -> str:
    """Перевод одной строки: сначала БД, затем DeepL. Async из-за get_dictionary."""
    if not text or not str(text).strip():
        return str(text) if text is not None else ""
    return await get_translator().translate(text, lang)


async def _homework_text(tasks: list[dict], lang: str) -> str:
    lines = [t(lang, "homework_title")]
    if not tasks:
        lines.append(t(lang, "no_homework"))
        return "\n".join(lines)
    for task in tasks:
        icon = "✅" if task.get("done") else "☐"
        due = f" (📅 {task['due_date']})" if task.get("due_date") else ""
        subj = await _tr(task.get("subject") or "", lang)
        text = await _tr(task.get("text") or "", lang)
        lines.append(f"\n{icon} <b>{subj}</b>{due}\n   {text}")
    return "\n".join(lines)


# ── Schedule ───────────────────────────────────────────────────────────────────


def get_on_date() -> date:
    today = datetime.today().date()
    if datetime.now().hour < 15:
        return today
    delta = 3 if today.weekday() >= 4 else 1
    return today + timedelta(days=delta)


@router.message(
    F.text.func(
        lambda t: (
            "Расписание" in t
            or "Розклад" in t
            or "Tvarkaraštis" in t
            or "Schedule" in t
        )
    )
)
@router.message(Command("schedule"))
async def show_schedule(msg: Message, bot: Bot):
    user = await get_user(msg.chat.id)
    if not user:
        await msg.answer(t("ru", "not_subscribed"))
        return
    lang = user["lang"]
    client = TamoClient(user["tamo_user"], user["tamo_pass"])
    if not client.is_logged_in:
        ok = await client.login()
        if not ok:
            await msg.answer(t(lang, "tamo_login_fail"))
            await client.close()
            return
    
    on_date=get_on_date()
    schedule_data = await client.get_todays_schedule(on_date)
    
    template ="{number}. {s}-{e} {lesson} {teacher}"
    lines = [t(lang, "schedule_title", date=on_date)]
    if not schedule_data:
        lines.append(t(lang, "no_schedule"))
    else:
        fields = ["lesson", "teacher"]
        
        day_schedule = await get_translator().tr_list(
            schedule_data[0] if schedule_data else [], fields, lang
        )
        for lesson in day_schedule:
            lesson["s"] = "{h}:{m}".format(**lesson["start"])
            lesson["e"] = "{h}:{m}".format(**lesson["end"])
            for field in fields:
                idx = f"{field}_translated"
                if idx in lesson:
                    lesson[field] = lesson[idx]
            lines.append(template.format(**defaultdict(lambda: "", lesson)))

    text = "\n".join(lines)
    sent = await send_message(bot, msg, text)
    if not schedule_data and sent:
        schedule_auto_delete(bot, msg.chat.id, sent.message_id, msg.message_id)

# ── Homework (только на «сегодня» по правилу 15:00, одно сообщение-checklist) ───
@router.message(
    F.text.in_({t(lang, "btn_homework_short") for lang in LANG_NAMES})
    | F.text.func(
        lambda x: any(w in (x or "") for w in ["Домашние", "Домашні", "Namų", "Homework"])
    )
)
@router.message(Command("homework"))
async def show_homework(msg: Message, bot: Bot):
    user = await get_user(msg.chat.id)
    if not user:
        await msg.answer(t("ru", "not_subscribed"))
        return
    lang = user["lang"]
    tasks = await get_tasks_for_display(msg.chat.id)
    due_str = (
        tasks[0].get("due_date")
        if tasks
        else (
            datetime.now().date().strftime("%Y-%m-%d")
            if datetime.now().hour < 15
            else (datetime.now().date() + timedelta(days=1)).strftime("%Y-%m-%d")
        )
    )
    tasks = await get_translator().tr_list(
        tasks, ["subject", "text"], lang, msg.chat.id
    )
    if BUSINESS_CONNECTION_ID and tasks:
        from aiogram.methods import SendChecklist
        checklist = build_input_checklist(
            tasks, lang, due_str,
            others_can_add_tasks=False,
            others_can_mark_tasks_as_done=True,
        )
        await bot(SendChecklist(
            business_connection_id=BUSINESS_CONNECTION_ID,
            chat_id=msg.chat.id,
            checklist=checklist,
        ))
        return
    text, keyboard = build_checklist_message(tasks, lang, due_str)
    sent = await send_message(bot, msg, text, reply_markup=keyboard)
    if not tasks and sent:
        schedule_auto_delete(bot, msg.chat.id, sent.message_id, msg.message_id)


# ── Другая дата: календарь (inline), затем домашка на выбранную дату ───────────


def _calendar_keyboard(min_date_str: str, max_date_str: str) -> InlineKeyboardMarkup:
    """Inline-календарь: кнопки с датами от min до max (формат DD.MM, callback hwdate:YYYY-MM-DD)."""
    try:
        min_d = datetime.strptime(min_date_str, "%Y-%m-%d").date()
        max_d = datetime.strptime(max_date_str, "%Y-%m-%d").date()
    except ValueError:
        return InlineKeyboardMarkup(inline_keyboard=[])
    buttons = []
    row = []
    d = min_d
    while d <= max_d:
        row.append(
            InlineKeyboardButton(
                text=d.strftime("%d.%m"),
                callback_data=f"hwdate:{d.strftime('%Y-%m-%d')}",
            )
        )
        if len(row) >= 4:
            buttons.append(row)
            row = []
        d += timedelta(days=1)
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.message(F.text.in_({t(lang, "btn_other_date") for lang in LANG_NAMES}))
async def show_other_date_calendar(msg: Message, bot: Bot):
    user = await get_user(msg.chat.id)
    if not user:
        await msg.answer(t("ru", "not_subscribed"))
        return
    min_d, max_d = await get_task_due_date_bounds(msg.chat.id)
    if not min_d or not max_d:
        sent = await msg.answer(t(user["lang"], "no_homework"))
        schedule_auto_delete(bot, msg.chat.id, sent.message_id, msg.message_id)
        return
    await msg.answer(
        t(user["lang"], "choose_date"),
        reply_markup=_calendar_keyboard(min_d, max_d),
    )


@router.callback_query(F.data.startswith("hwdate:"))
async def calendar_pick_date(callback: CallbackQuery, bot: Bot):
    date_str = callback.data.replace("hwdate:", "")
    user = await get_user(callback.message.chat.id)
    if not user:
        await callback.answer()
        return
    lang = user["lang"]
    tasks = await get_tasks_for_display(callback.message.chat.id, for_date_str=date_str)
    tasks = await get_translator().tr_list(
        tasks, ["subject", "text"], lang, callback.message.chat.id
    )
    if BUSINESS_CONNECTION_ID and tasks:
        from aiogram.methods import SendChecklist
        checklist = build_input_checklist(
            tasks, lang, date_str,
            others_can_add_tasks=False,
            others_can_mark_tasks_as_done=True,
        )
        await bot(SendChecklist(
            business_connection_id=BUSINESS_CONNECTION_ID,
            chat_id=callback.message.chat.id,
            checklist=checklist,
        ))
        try:
            await callback.message.delete()
        except Exception:
            pass
    else:
        text, keyboard = build_checklist_message(tasks, lang, date_str)
        try:
            await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
        except Exception:
            pass
    await callback.answer()


# ── Checkbox toggle (обновляем одно сообщение-checklist на ту же дату) ──────────


@router.callback_query(F.data.startswith("toggle:"))
async def toggle_task(callback: CallbackQuery, bot: Bot):
    task_id = int(callback.data.split(":")[1])
    await toggle_task_done(task_id)
    user = await get_user(callback.message.chat.id)
    if not user:
        await callback.answer()
        return
    lang = user["lang"]
    all_tasks = await get_tasks(callback.message.chat.id)
    due_date = None
    for task in all_tasks:
        if task.get("id") == task_id:
            due_date = task.get("due_date")
            break
    if due_date:
        tasks = await get_tasks_for_display(callback.message.chat.id, for_date_str=due_date)
    else:
        tasks = await get_tasks_for_display(callback.message.chat.id)
    tasks = await get_translator().tr_list(
        tasks, ["subject", "text"], lang, callback.message.chat.id
    )
    text, keyboard = build_checklist_message(tasks, lang, due_date)
    try:
        await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    except Exception:
        pass
    await callback.answer()


# ── Diary (grades) ─────────────────────────────────────────────────────────────


def _format_grade_date(grade_date_str: str | None) -> str:
    """YYYY-MM-DD -> DD.MM.YYYY."""
    if not grade_date_str:
        return ""
    try:
        d = datetime.strptime(grade_date_str, "%Y-%m-%d").date()
        return d.strftime("%d.%m.%Y")
    except ValueError:
        return grade_date_str


def _format_created_at(created_at_str: str | None) -> str:
    """Format DB created_at for display."""
    if not created_at_str:
        return ""
    try:
        # SQLite datetime format
        if "T" in created_at_str:
            dt = datetime.fromisoformat(created_at_str.replace("Z", "+00:00"))
        else:
            dt = datetime.strptime(created_at_str[:19], "%Y-%m-%d %H:%M:%S")
        return dt.strftime("%d.%m %H:%M")
    except (ValueError, TypeError):
        return created_at_str or ""


@router.message(
    F.text.func(
        lambda txt: any(w in txt for w in ["Дневник", "Щоденник", "Dienynas", "Diary"])
    )
)
@router.message(Command("diary"))
async def show_diary(msg: Message, bot: Bot):
    """Дневник: только данные текущего пользователя из API, сериализация в Grade, красивый вывод по дням."""
    user = await get_user(msg.chat.id)
    if not user:
        await msg.answer(t("ru", "not_subscribed"))
        return
    lang = user["lang"]
    client = TamoClient(user["tamo_user"], user["tamo_pass"])
    if not client.is_logged_in:
        ok = await client.login()
        if not ok:
            await msg.answer(t(lang, "tamo_login_fail"))
            if hasattr(client, "close"):
                await client.close()
            return
    api_grades = await client.get_grades()
    if hasattr(client, "close"):
        await client.close()
    await upsert_grades(msg.chat.id, api_grades)
    grades = await get_grades(msg.chat.id)

    lines = [t(lang, "diary_title"), ""]
    if not grades:
        lines.append(t(lang, "no_data"))
        sent = await msg.answer("\n".join(lines), parse_mode="HTML")
        await increment_messages_sent()
        schedule_auto_delete(bot, msg.chat.id, sent.message_id, msg.message_id)
        return

    # Группировка по дате (grade_date), внутри по предмету
    by_date: dict[str, list[dict]] = {}
    for g in grades:
        d = g.get("grade_date") or ""
        by_date.setdefault(d, []).append(g)
    for date_key in sorted(by_date.keys(), reverse=True):
        date_display = _format_grade_date(date_key) if date_key else "—"
        lines.append("━━ 📅 " + date_display + " ━━")
        for g in by_date[date_key]:
            subj = g.get("subject") or ""
            subj_tr = await _tr(subj, lang)
            emoji = get_subject_emoji(subj)
            topic = await _tr(g.get("topic") or "", lang) if g.get("topic") else ""
            desc = await _tr(g.get("description") or "", lang) if g.get("description") else ""
            teacher = g.get("teacher") or ""
            grade_val = g.get("grade", "")
            parts = [f"<b>{grade_val}</b>", f"{emoji} {subj_tr}"]
            if desc:
                parts.append("<i>%s</i>" % desc[:30])
            
            if topic:
                parts.append(f"Тема: {topic[:60]}")
            if teacher:
                parts.append(f"👤 {teacher}")
            lines.append(" " + " |".join(parts))
        lines.append("")
    await msg.answer("\n".join(lines).strip(), parse_mode="HTML")
    await increment_messages_sent()


# ── Exams ──────────────────────────────────────────────────────────────────────


@router.message(
    F.text.func(
        lambda t: any(
            w in t for w in ["Контрольные", "Контрольні", "Atsiskaitymai", "Exams"]
        )
    )
)
@router.message(Command("exams"))
async def show_exams(msg: Message, bot: Bot):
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
            subj = await _tr(exam.get("subject") or "", lang)
            date_str = f"📅 {exam['exam_date']}" if exam.get("exam_date") else "📅 ?"
            desc = await _tr(exam.get("description") or "", lang)
            lines.append(f"\n📝 <b>{subj}</b> — {date_str}")
            if desc:
                lines.append(f"   {desc}")
    sent = await msg.answer("\n".join(lines), parse_mode="HTML")
    await increment_messages_sent()
    if not exams and sent:
        schedule_auto_delete(bot, msg.chat.id, sent.message_id, msg.message_id)


# ── Lessons ────────────────────────────────────────────────────────────────────


@router.message(
    F.text.func(lambda t: any(w in t for w in ["Уроки", "Pamokos", "Lessons"]))
)
@router.message(Command("lessons"))
async def show_lessons(msg: Message, bot: Bot):
    user = await get_user(msg.chat.id)
    if not user:
        await msg.answer(t("ru", "not_subscribed"))
        return
    lang = user["lang"]
    client = TamoClient(user["tamo_user"], user["tamo_pass"])
    ok = await client.login()
    if not ok:
        await client.close()
        await msg.answer(t(lang, "tamo_login_fail"))
        return
    lessons_data = await client.get_lessons()
    await client.close()

    lines_lessons = [t(lang, "lessons_title")]
    for lesson in lessons_data or []:
        subj = await get_translator().translate(lesson.get("subject", "") or "", lang)
        time_ = lesson.get("time", "")
        topic = await get_translator().translate(lesson.get("topic", "") or "", lang)
        lines_lessons.append(f"\n🏫 <b>{subj}</b> {time_}")
        if topic:
            lines_lessons.append(f"   📖 {topic}")

    text_lessons = "\n".join(lines_lessons)
    if lessons_data:
        await msg.answer(text_lessons, parse_mode="HTML")
    else:
        sent = await msg.answer(text_lessons, parse_mode="HTML")
        if sent:
            schedule_auto_delete(bot, msg.chat.id, sent.message_id, msg.message_id)
    await increment_messages_sent()


# ── Messages ───────────────────────────────────────────────────────────────────


@router.message(
    F.text.func(
        lambda t: any(
            w in t for w in ["Сообщения", "Повідомлення", "Žinutės", "Messages"]
        )
    )
)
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
            sender = await _tr(m.get("sender") or "", lang)
            subject = await _tr(m.get("subject") or "", lang)
            body = await _tr(m.get("body") or "", lang)
            read_icon = "📭" if m["is_read"] else "📬"
            date_str = f" ({m['sent_at']})" if m.get("sent_at") else ""
            lines.append(f"\n{read_icon} <b>{sender}</b>{date_str}")
            if subject:
                lines.append(f"   📌 {subject}")
            lines.append(f"   {body[:200]}")

    await msg.answer("\n".join(lines), parse_mode="HTML")
    await increment_messages_sent()


# ── Fallback: обрабатываем апдейты, не попавшие в другие хендлеры ─────────────
# Убирает лог "Update is not handled" (случайный текст, неизвестный callback и т.п.)


@router.callback_query()
async def fallback_callback(callback: CallbackQuery) -> None:
    """Любой callback без своего хендлера — просто отвечаем, чтобы снять «загрузку»."""
    await callback.answer()


@router.message()
async def fallback_message(msg: Message, state: FSMContext) -> None:
    """Любое сообщение без своего хендлера — подсказка и актуальная клавиатура меню."""
    user = await get_user(msg.chat.id)
    lang = user["lang"] if user else "ua"
    if not user:
        reply_markup = unsubscribed_menu(lang)
    else:
        data = await state.get_data()
        menu = data.get("menu", "main")
        if menu == "master":
            reply_markup = master_submenu(lang)
        elif menu == "more":
            reply_markup = more_menu(lang)
        elif menu == "reference":
            reply_markup = reference_menu(lang)
        elif menu == "settings":
            silent = bool(user.get("silent", 0))
            reply_markup = settings_menu(lang, silent)
        else:
            reply_markup = main_menu(lang, user.get("telegram_username"))
    await msg.answer(t(lang, "use_menu"), reply_markup=reply_markup)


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
