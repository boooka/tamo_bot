"""
All DB operations using SQLAlchemy 2.0 async style.
Each function opens its own session — simple and safe for a single-process bot.
"""

import logging
from sqlalchemy import select, update, delete, func
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from config import encrypt, decrypt
from db.models import (
    AsyncSession,
    User,
    Task,
    Grade,
    Exam,
    TamoMessage,
    ScheduleMessage,
    BotStats,
)

logger = logging.getLogger(__name__)
# ── helpers ────────────────────────────────────────────────────────────────────


def _user_to_dict(row: User) -> dict:
    return {
        "chat_id": row.chat_id,
        "telegram_username": getattr(row, "telegram_username", None) or None,
        "tamo_user": row.tamo_user,
        "tamo_pass": decrypt(row.tamo_pass),
        "tamo_raw": row.tamo_raw,
        "lang": row.lang,
        "silent": getattr(row, "silent", 0) or 0,
    }


# ── Users ──────────────────────────────────────────────────────────────────────


async def add_user(
    chat_id: int,
    username: str,
    password: str,
    lang: str = "ru",
    telegram_username: str | None = None,
) -> None:
    async with AsyncSession() as session:
        async with session.begin():
            stmt = (
                sqlite_insert(User)
                .values(
                    chat_id=chat_id,
                    telegram_username=telegram_username,
                    tamo_user=username,
                    tamo_pass=encrypt(password),
                    tamo_raw=password,
                    lang=lang,
                    active=1,
                )
                .on_conflict_do_update(
                    index_elements=["chat_id"],
                    set_={
                        "telegram_username": telegram_username,
                        "tamo_user": username,
                        "tamo_pass": encrypt(password),
                        "lang": lang,
                        "active": 1,
                    },
                )
            )
            await session.execute(stmt)


async def update_telegram_username(chat_id: int, telegram_username: str | None) -> None:
    """Обновить Telegram username пользователя (для проверки админа)."""
    async with AsyncSession() as session:
        async with session.begin():
            await session.execute(
                update(User).where(User.chat_id == chat_id).values(
                    telegram_username=telegram_username
                )
            )


async def remove_user(chat_id: int) -> None:
    async with AsyncSession() as session:
        async with session.begin():
            await session.execute(
                update(User).where(User.chat_id == chat_id).values(active=0)
            )


async def remove_user_by_login(tamo_user: str) -> bool:
    async with AsyncSession() as session:
        async with session.begin():
            result = await session.execute(
                select(User).where(User.tamo_user == tamo_user, User.active == 1)
            )
            user = result.scalar_one_or_none()
            if user is None:
                return False
            user.active = 0
            return True


async def get_user(chat_id: int) -> dict | None:
    async with AsyncSession() as session:
        result = await session.execute(
            select(User).where(User.chat_id == chat_id, User.active == 1)
        )
        row = result.scalar_one_or_none()
        return _user_to_dict(row) if row else None


async def get_user_by_login(tamo_user: str) -> dict | None:
    async with AsyncSession() as session:
        result = await session.execute(
            select(User).where(User.tamo_user == tamo_user, User.active == 1)
        )
        row = result.scalar_one_or_none()
        return _user_to_dict(row) if row else None


async def set_user_lang(chat_id: int, lang: str) -> None:
    async with AsyncSession() as session:
        async with session.begin():
            await session.execute(
                update(User).where(User.chat_id == chat_id).values(lang=lang)
            )


async def set_user_silent(chat_id: int, silent: bool) -> None:
    async with AsyncSession() as session:
        async with session.begin():
            await session.execute(
                update(User).where(User.chat_id == chat_id).values(silent=1 if silent else 0)
            )


async def get_all_active_users() -> list[dict]:
    async with AsyncSession() as session:
        result = await session.execute(select(User).where(User.active == 1))
        return [_user_to_dict(r) for r in result.scalars()]


async def count_active_users() -> int:
    async with AsyncSession() as session:
        result = await session.execute(
            select(func.count()).select_from(User).where(User.active == 1)
        )
        return result.scalar_one()


# ── Tasks (Homework) ───────────────────────────────────────────────────────────


async def get_tasks(chat_id: int) -> list[dict]:
    async with AsyncSession() as session:
        result = await session.execute(
            select(Task).where(Task.chat_id == chat_id).order_by(Task.due_date, Task.id)
        )
        return [
            {
                "id": r.id,
                "chat_id": r.chat_id,
                "subject": r.subject,
                "text": r.text,
                "due_date": r.due_date,
                "done": r.done,
            }
            for r in result.scalars()
        ]


def _display_date_today_or_tomorrow() -> str:
    """Дата для отображения домашки: до 15:00 — сегодня, с 15:00 — завтра (YYYY-MM-DD)."""
    from datetime import datetime, timedelta
    now = datetime.now()
    if now.hour < 15:
        return now.date().strftime("%Y-%m-%d")
    return (now.date() + timedelta(days=1)).strftime("%Y-%m-%d")


async def get_tasks_for_display(
    chat_id: int, for_date_str: str | None = None
) -> list[dict]:
    """Домашка на одну дату: for_date_str YYYY-MM-DD или None (логика 15:00). Храним всю, отдаём только на выбранный день."""
    date_str = for_date_str or _display_date_today_or_tomorrow()
    async with AsyncSession() as session:
        result = await session.execute(
            select(Task)
            .where(Task.chat_id == chat_id, Task.due_date == date_str)
            .order_by(Task.id)
        )
        return [
            {
                "id": r.id,
                "chat_id": r.chat_id,
                "subject": r.subject,
                "text": r.text,
                "due_date": r.due_date,
                "done": r.done,
            }
            for r in result.scalars()
        ]


async def get_task_due_date_bounds(chat_id: int) -> tuple[str | None, str | None]:
    """Минимальная и максимальная due_date по задачам пользователя (YYYY-MM-DD) для календаря."""
    async with AsyncSession() as session:
        result = await session.execute(
            select(func.min(Task.due_date), func.max(Task.due_date)).where(
                Task.chat_id == chat_id, Task.due_date.isnot(None)
            )
        )
        row = result.one()
        return (row[0], row[1])


async def upsert_tasks(chat_id: int, new_tasks: list[dict]) -> list[dict]:
    """Insert tasks not yet in DB (by tamo_hash). Returns newly added ones."""
    async with AsyncSession() as session:
        async with session.begin():
            existing = set(
                row[0]
                for row in (
                    await session.execute(
                        select(Task.tamo_hash).where(Task.chat_id == chat_id)
                    )
                ).all()
            )
            added = []
            for task in new_tasks:
                if task["tamo_hash"] not in existing:
                    session.add(
                        Task(
                            chat_id=chat_id,
                            subject=task["subject"],
                            text=task["text"],
                            due_date=task.get("due_date"),
                            tamo_hash=task["tamo_hash"],
                        )
                    )
                    added.append(task)
            return added


async def toggle_task_done(task_id: int) -> bool:
    """Flip done flag. Returns new done value."""
    async with AsyncSession() as session:
        async with session.begin():
            task = await session.get(Task, task_id)
            if task is None:
                return False
            task.done = 0 if task.done else 1
            return bool(task.done)


async def count_done_tasks(chat_id: int) -> int:
    async with AsyncSession() as session:
        result = await session.execute(
            select(func.count())
            .select_from(Task)
            .where(Task.chat_id == chat_id, Task.done == 1)
        )
        return result.scalar_one()


async def get_best_user() -> dict | None:
    """User with the most completed tasks."""
    async with AsyncSession() as session:
        result = await session.execute(
            select(User.tamo_user, func.count(Task.id).label("done_count"))
            .join(Task, Task.chat_id == User.chat_id)
            .where(Task.done == 1, User.active == 1)
            .group_by(User.chat_id)
            .order_by(func.count(Task.id).desc())
            .limit(1)
        )
        row = result.first()
        return (
            {"tamo_user": row.tamo_user, "done_count": row.done_count} if row else None
        )


async def clear_tasks(chat_id: int) -> None:
    async with AsyncSession() as session:
        async with session.begin():
            await session.execute(delete(Task).where(Task.chat_id == chat_id))


# ── Grades (Diary) ─────────────────────────────────────────────────────────────


async def get_grades(chat_id: int) -> list[dict]:
    async with AsyncSession() as session:
        result = await session.execute(
            select(Grade)
            .where(Grade.chat_id == chat_id)
            .order_by(Grade.grade_date.desc(), Grade.id.desc())
            .limit(50)
        )
        return [
            {
                "id": r.id,
                "subject": r.subject,
                "topic": getattr(r, "topic", None),
                "grade": r.grade,
                "grade_date": r.grade_date,
                "description": r.description,
                "teacher": getattr(r, "teacher", None),
                "created_at": r.created_at,
            }
            for r in result.scalars()
        ]


async def upsert_grades(chat_id: int, new_grades: list[dict]) -> list[dict]:
    async with AsyncSession() as session:
        async with session.begin():
            existing = set(
                row[0]
                for row in (
                    await session.execute(
                        select(Grade.tamo_hash).where(Grade.chat_id == chat_id)
                    )
                ).all()
            )
            added = []
            for g in new_grades:
                if g["tamo_hash"] not in existing:
                    session.add(
                        Grade(
                            chat_id=chat_id,
                            subject=g["subject"],
                            topic=g.get("topic"),
                            grade=g["grade"],
                            grade_date=g.get("grade_date"),
                            description=g.get("description"),
                            teacher=g.get("teacher"),
                            tamo_hash=g["tamo_hash"],
                        )
                    )
                    added.append(g)
            return added


# ── Exams ──────────────────────────────────────────────────────────────────────


async def get_exams(chat_id: int) -> list[dict]:
    async with AsyncSession() as session:
        result = await session.execute(
            select(Exam).where(Exam.chat_id == chat_id).order_by(Exam.exam_date)
        )
        return [
            {
                "id": r.id,
                "subject": r.subject,
                "exam_date": r.exam_date,
                "description": r.description,
            }
            for r in result.scalars()
        ]


async def upsert_exams(chat_id: int, new_exams: list[dict]) -> list[dict]:
    async with AsyncSession() as session:
        async with session.begin():
            existing = set(
                row[0]
                for row in (
                    await session.execute(
                        select(Exam.tamo_hash).where(Exam.chat_id == chat_id)
                    )
                ).all()
            )
            added = []
            for e in new_exams:
                if e["tamo_hash"] not in existing:
                    session.add(
                        Exam(
                            chat_id=chat_id,
                            subject=e["subject"],
                            exam_date=e.get("exam_date"),
                            description=e.get("description"),
                            tamo_hash=e["tamo_hash"],
                        )
                    )
                    added.append(e)
            return added


# ── Tamo Messages ──────────────────────────────────────────────────────────────
async def get_tamo_messages(chat_id: int) -> list[dict]:
    async with AsyncSession() as session:
        result = await session.execute(
            select(TamoMessage)
            .where(TamoMessage.chat_id == chat_id)
            .order_by(TamoMessage.sent_at.desc())
            .limit(20)
        )
        return [
            {
                "id": r.id,
                "sender": r.sender,
                "subject": r.subject,
                "body": r.body,
                "sent_at": r.sent_at,
                "is_read": r.is_read,
            }
            for r in result.scalars()
        ]


async def upsert_tamo_messages(chat_id: int, new_msgs: list[dict]) -> list[dict]:
    async with AsyncSession() as session:
        async with session.begin():
            existing = set(
                row[0]
                for row in (
                    await session.execute(
                        select(TamoMessage.tamo_hash).where(
                            TamoMessage.chat_id == chat_id
                        )
                    )
                ).all()
            )
            added = []
            for m in new_msgs:
                if m["tamo_hash"] not in existing:
                    session.add(
                        TamoMessage(
                            chat_id=chat_id,
                            sender=m["sender"],
                            subject=m.get("subject"),
                            body=m["body"],
                            sent_at=m.get("sent_at"),
                            tamo_hash=m["tamo_hash"],
                        )
                    )
                    added.append(m)
            return added


async def mark_messages_read(chat_id: int) -> None:
    async with AsyncSession() as session:
        async with session.begin():
            await session.execute(
                update(TamoMessage)
                .where(TamoMessage.chat_id == chat_id)
                .values(is_read=1)
            )


async def count_all_tamo_messages() -> int:
    async with AsyncSession() as session:
        result = await session.execute(select(func.count()).select_from(TamoMessage))
        return result.scalar_one()


async def count_read_tamo_messages() -> int:
    async with AsyncSession() as session:
        result = await session.execute(
            select(func.count())
            .select_from(TamoMessage)
            .where(TamoMessage.is_read == 1)
        )
        return result.scalar_one()


# ── Schedule message ───────────────────────────────────────────────────────────


async def save_message_id(chat_id: int, message_id: int) -> None:
    async with AsyncSession() as session:
        async with session.begin():
            stmt = (
                sqlite_insert(ScheduleMessage)
                .values(
                    chat_id=chat_id,
                    message_id=message_id,
                )
                .on_conflict_do_update(
                    index_elements=["chat_id"],
                    set_={"message_id": message_id, "updated_at": func.datetime("now")},
                )
            )
            await session.execute(stmt)


async def get_message_id(chat_id: int) -> int | None:
    async with AsyncSession() as session:
        row = await session.get(ScheduleMessage, chat_id)
        return row.message_id if row else None


async def delete_message_id(chat_id: int) -> None:
    async with AsyncSession() as session:
        async with session.begin():
            await session.execute(
                delete(ScheduleMessage).where(ScheduleMessage.chat_id == chat_id)
            )


# ── Bot stats ──────────────────────────────────────────────────────────────────


async def increment_messages_sent(count: int = 1) -> None:
    async with AsyncSession() as session:
        async with session.begin():
            stats = await session.get(BotStats, 1)
            if stats:
                stats.messages_sent += count


async def get_bot_stats() -> dict:
    async with AsyncSession() as session:
        stats = await session.get(BotStats, 1)
        return {
            "messages_sent": stats.messages_sent if stats else 0,
            "messages_read": await count_read_tamo_messages(),
            "users": await count_active_users(),
        }
