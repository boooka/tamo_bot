"""Общие клавиатуры и сборка checklist (текст и при наличии Business — InputChecklist)."""

from datetime import date, datetime
from typing import TYPE_CHECKING

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from i18n import t, get_subject_emoji

if TYPE_CHECKING:
    from aiogram.types import InputChecklist, InputChecklistTask


def _format_due_display(due_date_str: str | None) -> str:
    """YYYY-MM-DD -> DD.MM.YYYY."""
    if not due_date_str:
        return date.today().strftime("%d.%m.%Y")
    try:
        d = datetime.strptime(due_date_str, "%Y-%m-%d").date()
        return d.strftime("%d.%m.%Y")
    except ValueError:
        return due_date_str


def build_checklist_message(
    tasks: list[dict], lang: str, due_date_str: str | None
) -> tuple[str, InlineKeyboardMarkup | None]:
    """
    Одно сообщение-checklist на один день: заголовок с датой, каждый таск — чекбокс с emoji предмета.
    Возвращает только текст и None для клавиатуры (без «пустых» инлайн-кнопок с юникодом).
    tasks уже с subject_translated, text_translated.
    """
    date_display = _format_due_display(due_date_str)
    title = t(lang, "homework_for_date", date=date_display)
    if not tasks:
        return title + "\n\n" + t(lang, "no_homework"), None
    lines = [title, ""]
    for task in tasks:
        icon = "✅" if task.get("done") else "☐"
        subj = task.get("subject_translated") or task.get("subject", "")
        text_task = (task.get("text_translated") or task.get("text", "") or "").strip()
        emoji = get_subject_emoji(task.get("subject", ""))
        line = f"{icon} {emoji} <b>{subj}</b>: {text_task[:80]}" if text_task else f"{icon} {emoji} <b>{subj}</b>"
        lines.append(line)
    return "\n".join(lines), None


def build_input_checklist(
    tasks: list[dict], lang: str, due_date_str: str | None,
    others_can_add_tasks: bool = False,
    others_can_mark_tasks_as_done: bool = True,
) -> "InputChecklist":
    """
    Собирает InputChecklist для send_checklist (Telegram Business).
    Требует business_connection_id. tasks — с subject_translated, text_translated.
    """
    from aiogram.types import InputChecklist, InputChecklistTask

    date_display = _format_due_display(due_date_str)
    title = t(lang, "homework_for_date", date=date_display)
    input_tasks: list[InputChecklistTask] = []
    for task in tasks:
        subj = task.get("subject_translated") or task.get("subject", "")
        text_task = (task.get("text_translated") or task.get("text", "") or "").strip()
        emoji = get_subject_emoji(task.get("subject", ""))
        text = f"{emoji} {subj}: {text_task[:90]}" if text_task else f"{emoji} {subj}"
        if len(text) > 100:
            text = text[:97] + "..."
        tid = int(task.get("id", 0)) or (hash(task.get("tamo_hash", "")) % 2**31)
        if tid <= 0:
            tid = abs(tid) + 1
        input_tasks.append(InputChecklistTask(id=tid, text=text))
    return InputChecklist(
        title=title,
        tasks=input_tasks,
        others_can_add_tasks=others_can_add_tasks,
        others_can_mark_tasks_as_done=others_can_mark_tasks_as_done,
    )


def homework_keyboard(tasks: list[dict]) -> InlineKeyboardMarkup | None:
    """Для планировщика: клавиатура не используется (checklist только текст)."""
    return None
