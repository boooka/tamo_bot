"""
Async wrapper around TamoAPI (https://github.com/justinas2314/Tamo-API).

Install:
    git clone https://github.com/justinas2314/Tamo-API.git
    cp -r Tamo-API/TamoAPI ./TamoAPI

All methods return normalized dicts. TODO blocks show exact mapping from
TamoAPI raw output — uncomment after installing the library.
"""
import hashlib
import logging

logger = logging.getLogger(__name__)


def _hash(*parts) -> str:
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
        self._session = TamoSession(self.username, self.password, check_incorrect_login=False, timeout=self.timeout)
        self._session = await self._session.__aenter__()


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

    async def get_todays_schedule(self) -> list[dict]:
        """
        Returns list of lessons for today.
        Shape: [{'subject': str, 'time': str, 'teacher': str}]
        """
        # TODO: 
        week_schedule = await self._session.tvarkarastis()
        return [
            [
                {
                'subject': lesson['dalykas'].split('\n')[0],
                'time': lesson.get('laikas', ''),
                'teacher': ' '.join(lesson['dalykas'].split(' ')[-2]),
            } for lesson in day_schedule]
            for day_schedule in week_schedule]
        raise NotImplementedError

    async def get_homework(self) -> list[dict]:
        """Returns: [{'subject', 'text', 'due_date', 'tamo_hash'}]"""
        # TODO:
        raw = await self._session.namu_darbai()
        result = []
        for item in raw:
            subj = item.get('dalykas', '')
            text = item.get('namu darbas', '')
            due  = _fmt_date(item.get('atlikimo data'))
            result.append({'subject': subj, 'text': text, 'due_date': due, 'tamo_hash': _hash(subj, text, due)})
        return result
        
    async def get_grades(self) -> list[dict]:
        """Returns: [{'subject', 'grade', 'grade_date', 'description', 'tamo_hash'}]"""
        # TODO:
        raw = await self._session.dienynas()
        result = []
        for item in raw:
            subj  = item.get('dalykas', '')
            grade = str(item.get('pazymys', ''))
            gdate = _fmt_date(item.get('data'))
            desc  = item.get('komentaras', '')
            result.append({'subject': subj, 'grade': grade, 'grade_date': gdate,
                           'description': desc, 'tamo_hash': _hash(subj, grade, gdate)})
        return result

    async def get_exams(self) -> list[dict]:
        """Returns: [{'subject', 'exam_date', 'description', 'tamo_hash'}]"""
        # TODO:
        raw = await self._session.atsiskaitomieji_darbai()
        result = []
        for item in raw:
            subj  = item.get('dalykas', '')
            edate = _fmt_date(item.get('data'))
            desc  = item.get('tema', '')
            result.append({'subject': subj, 'exam_date': edate, 'description': desc,
                           'tamo_hash': _hash(subj, edate)})
        return result

    async def get_lessons(self) -> list[dict]:
        """Returns: [{'subject', 'time', 'topic'}]"""
        # TODO:
        raw = await self._session.pamokos()
        return [
            {'subject': l.get('dalykas',''), 'time': l.get('laikas',''), 'topic': l.get('tema','')}
            for l in raw
        ]

    async def get_messages(self) -> list[dict]:
        """Returns: [{'sender', 'subject', 'body', 'sent_at', 'tamo_hash'}]"""
        # TODO:
        raw = await self._session.pranesimai()
        result = []
        for item in raw:
            sender  = item.get('siuntejas', '')
            subject = item.get('tema', '')
            body    = item.get('tekstas', '')
            sent_at = _fmt_date(item.get('data'))
            result.append({'sender': sender, 'subject': subject, 'body': body,
                           'sent_at': sent_at, 'tamo_hash': _hash(sender, body, sent_at)})
        return result
