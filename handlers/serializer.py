"""
Модели и сериализаторы для данных из Tamo API и ответов пользователю.
Преобразование сырых ответов API в нормализованные структуры по моделям.
"""

import hashlib
from datetime import datetime
from typing import Any

from pydantic import BaseModel, model_serializer


def _hash(*parts: Any) -> str:
    return hashlib.md5("|".join(str(p) for p in parts).encode()).hexdigest()


def _fmt_date(d: dict | None) -> str | None:
    if not d:
        return None
    try:
        return f"{d['y']:04d}-{d['m']:02d}-{d['d']:02d}"
    except (KeyError, TypeError):
        return None


class Topic(BaseModel):
    """Тема урока."""

    name: str
    description: str = ""


class Teacher(BaseModel):
    """Учитель."""

    name: str
    description: str = ""


class Subject(BaseModel):
    """Предмет."""

    name: str
    teacher: Teacher | None = None


class Lesson(BaseModel):
    """Занятие: время, предмет, тема (для расписания)."""

    due_at: datetime | str = ""
    create_at: datetime | str = ""
    subject: str = ""
    topic: str = ""
    teacher: str = ""

    @model_serializer(mode="plain")
    def serialize_model(self) -> dict[str, Any]:
        return {
            "subject": self.subject,
            "topic": self.topic,
            "teacher": self.teacher,
            "due_at": self.due_at,
            "create_at": self.create_at,
        }


def homework_from_tamo_raw(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Преобразовать сырой ответ Tamo API (namu_darbai) в список нормализованных записей.
    Каждый элемент: {'subject', 'text', 'due_date', 'tamo_hash'}.
    """
    result: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        subj = item.get("dalykas") or item.get("subject") or ""
        text = (
            item.get("namu darbas") or item.get("namu_darbas") or item.get("text") or ""
        )
        due = _fmt_date(item.get("atlikimo data") or item.get("due_date"))
        result.append(
            {
                "subject": subj if isinstance(subj, str) else str(subj),
                "text": text if isinstance(text, str) else str(text),
                "due_date": due,
                "tamo_hash": _hash(subj, text, due),
            }
        )
    return result


class Homework(BaseModel):
    """Домашнее задание (нормализованная запись для ответа)."""

    text: str
    due_at: str | None = None
    create_at: str | None = None
    subject: str = ""
    tamo_hash: str = ""

    @model_serializer(mode="plain")
    def to_dict(self) -> dict[str, Any]:
        return {
            "subject": self.subject,
            "text": self.text,
            "due_date": self.due_at,
            "tamo_hash": self.tamo_hash,
        }
