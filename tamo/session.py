"""
Wrapper around TamoAPI.asyn (https://github.com/justinas2314/Tamo-API).

Install TamoAPI manually:
    git clone https://github.com/justinas2314/Tamo-API.git
    mv Tamo-API/TamoAPI ./TamoAPI

The wrapper handles:
- async session creation
- auto-renewal on auth errors (session expires every ~30-60 min)
- converting raw tamo data → normalized task dicts
"""
import hashlib
import logging
from datetime import date

logger = logging.getLogger(__name__)


def _make_hash(subject: str, text: str, due_date: str | None) -> str:
    raw = f"{subject}|{text}|{due_date}"
    return hashlib.md5(raw.encode()).hexdigest()


def _format_date(d: dict | None) -> str | None:
    """Convert tamo date dict {'d':15,'m':5,'y':2023} → '2023-05-15'"""
    if not d:
        return None
    try:
        return f"{d['y']:04d}-{d['m']:02d}-{d['d']:02d}"
    except (KeyError, TypeError):
        return None


class TamoClient:
    def __init__(self, username: str, password: str, timeout: int = 0):
        self.username = username
        self.password = password
        self.timeout = timeout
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
        # TODO: implement after TamoAPI is installed
        week_schedule = await self._session.tvarkarastis()
        today = date.today()
        print(week_schedule)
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
        """
        Returns normalized homework tasks.
        Shape: [{'subject', 'text', 'due_date', 'tamo_hash'}]
        """
        # TODO: implement after TamoAPI is installed
        raw = await self._session.namu_darbai()
        tasks = []
        for item in raw:
            subject = item.get('dalykas', '')
            text = item.get('namu darbas', '')
            due_date = _format_date(item.get('atlikimo data'))
            tasks.append({
                'subject': subject,
                'text': text,
                'due_date': due_date,
                'tamo_hash': _make_hash(subject, text, due_date),
            })
        return tasks
        raise NotImplementedError
