"""
Async wrapper around TamoAPI (https://github.com/justinas2314/Tamo-API).

All methods return normalized dicts. Логирование удалённых вызовов через декоратор.
"""

from datetime import datetime, date, timedelta
import hashlib
import logging
import re

from handlers.serializer import homework_from_tamo_raw
from utils.logging_decorators import log_remote_call

logger = logging.getLogger(__name__)


def _hash(*parts: str | int) -> str:
    return hashlib.md5("|".join(str(p) for p in parts).encode()).hexdigest()


def _fmt_date(d: dict | None) -> str | None:
    if not d:
        return None
    try:
        return f"{d['y']:04d}-{d['m']:02d}-{d['d']:02d}"
    except (KeyError, TypeError):
        return None


class TamoClient:
    def __init__(self, username: str, password: str):
        self.username = username
        self.password = password
        self.timeout = 2
        self._session = None

    async def _get_session(self):
        # TODO: replace with actual TamoAPI import once library is installed:
        from TamoAPI.asyn import TamoSession

        self._session = TamoSession(
            self.username,
            self.password,
            check_incorrect_login=False,
            timeout=self.timeout,
        )
        self._session = await self._session.__aenter__()

    @log_remote_call("tamo")
    async def login(self) -> bool:
        """Returns True if login successful."""
        try:
            await self._get_session()
            return True
        except Exception as e:
            logger.error("Tamo login failed for %s: %s", self.username, e)
            return False

    async def close(self) -> None:
        if self._session:
            try:
                await self._session.__aexit__(None, None, None)
            except Exception:
                pass
            self._session = None
    
    @property
    def is_logged_in(self):
        return self._session is not None

    @log_remote_call("tamo")
    async def get_todays_schedule(self, on_date: date | None = None) -> list[list[dict]]:
        """
        Returns list of days, each day list of lessons.
        Shape: [[{'subject', 'time', 'teacher'}, ...], ...]
        """
        kwargs = {}
        full = on_date is None
        if not full:
            kwargs = {"savaite":on_date.strftime("%Y-%m-%d")}
        on_date = on_date or date.today()
        try:
            week_schedule = await self._session.tvarkarastis(**kwargs)
            if full:
                week_schedule = [week_schedule[on_date.weekday()]]
            return [
                [
                    {
                        "number": lesson.get("numeris"),
                        "start": lesson.get("pradzia"),
                        "end": lesson.get("pabaiga"),
                        "teacher": " ".join(lesson.get("dalykas").strip().split(" ")[-2:]),
                        "lesson": "".join(re.findall(r"^\s*([\w+\s+]+)\(?", lesson.get("dalykas").splitlines()[0])).strip(),
                        "lesson2": "".join(re.findall(r"\(([\w+\s+]+)\)", lesson.get("dalykas").splitlines()[0])).strip(),
                        "date": on_date + timedelta(days=week_schedule.index(day_schedule) - on_date.weekday()),
                    }
                    for lesson in day_schedule
                ]
                for day_schedule in (week_schedule or [])
            ]
        except Exception:
            return []

    @log_remote_call("tamo")
    async def get_homework(self) -> list[dict]:
        """Returns: [{'subject', 'text', 'due_date', 'tamo_hash'}]"""
        try:
            raw = await self._session.namu_darbai()
            return homework_from_tamo_raw(raw if isinstance(raw, list) else [])
        except Exception:
            return []

    @log_remote_call("tamo")
    async def get_grades(self, metai: int | None = None, menuo: int | None = None) -> list[dict]:
        """Returns: [{'subject', 'topic', 'grade', 'grade_date', 'description', 'teacher', 'tamo_hash'}]"""
        raw = await self._session.dienynas(metai, menuo)
        ivertinimai = raw.get("ivertinimai", []) if isinstance(raw, dict) else []
        result = []
        now = datetime.now()
        for item in ivertinimai:
            subj = item.get("dalykas", "")
            grade = str(item.get("ivertinimas", item.get("pazymys", "")))
            tipas = item.get("tipas", "")
            taisymo = item.get("taisymo data") or {}
            data = item.get("data") or {}
            day = taisymo.get("d") or data.get("d")
            month = taisymo.get("m")
            year = now.year
            if day is not None and month is not None:
                gdate = f"{year}-{int(month):02d}-{int(day):02d}"
            elif day is not None:
                gdate = f"{now.year}-{now.month:02d}-{int(day):02d}"
            else:
                gdate = None
            result.append(
                {
                    "subject": subj,
                    "topic": item.get("tema"),
                    "grade": grade,
                    "grade_date": gdate,
                    "description": tipas or item.get("komentaras", ""),
                    "teacher": item.get("mokytojas"),
                    "tamo_hash": _hash(subj, grade, gdate),
                }
            )
        return result

    @log_remote_call("tamo")
    async def get_exams(self) -> list[dict]:
        """Returns: [{'subject', 'exam_date', 'description', 'tamo_hash'}]"""
        # TODO:
        raw = await self._session.atsiskaitomieji_darbai()
        result = []
        for item in raw:
            subj = item.get("dalykas", "")
            edate = _fmt_date(item.get("data"))
            desc = item.get("tema", "")
            result.append(
                {
                    "subject": subj,
                    "exam_date": edate,
                    "description": desc,
                    "tamo_hash": _hash(subj, edate),
                }
            )
        return result

    @log_remote_call("tamo")
    async def get_lessons(self) -> list[dict]:
        """Returns: [{'subject', 'time', 'topic'}]"""
        # TODO:
        raw = await self._session.pamokos()
        return [
            {
                "subject": lesson.get("dalykas", ""),
                "time": lesson.get("laikas", ""),
                "topic": lesson.get("tema", ""),
            }
            for lesson in raw
        ]

    @log_remote_call("tamo")
    async def get_messages(self) -> list[dict]:
        """Returns: [{'sender', 'subject', 'body', 'sent_at', 'tamo_hash'}]"""
        # TODO:
        raw = await self._session.pranesimai()
        result = []
        for item in raw:
            sender = item.get("siuntejas", "")
            subject = item.get("tema", "")
            body = item.get("tekstas", "")
            sent_at = _fmt_date(item.get("data"))
            result.append(
                {
                    "sender": sender,
                    "subject": subject,
                    "body": body,
                    "sent_at": sent_at,
                    "tamo_hash": _hash(sender, body, sent_at),
                }
            )
        return result
