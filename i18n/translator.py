"""
Переводчик динамического контента (домашка, сообщения и т.д.) с литовского.
Сначала проверка таблицы dictionary, затем DeepL; каждый новый перевод сохраняется в БД.
Переводы считаются по запросу: собираем значения полей, переводим одним батчем, сохраняем по записям.
"""

from collections import defaultdict
import logging

from config import DEEPL_OPTIONS, TAMO_CONTENT_LANG
from i18n.strings import DEEPL_LANG_MAP
from sqlalchemy import select
from utils.logging_decorators import log_remote_call

logger = logging.getLogger(__name__)


# ── Dictionary (БД) ───────────────────────────────────────────────────────────


async def add_dictionary(
    chat_id: int | None,
    source_entity: str,
    target_entity: str,
    source_lang: str,
    target_lang: str,
) -> None:
    """Сохранить пару перевод в таблицу dictionary."""
    from db.models import AsyncSession, Dictionary

    async with AsyncSession() as session:
        async with session.begin():
            session.add(
                Dictionary(
                    chat_id=chat_id,
                    source_entity=source_entity,
                    target_entity=target_entity,
                    source_lang=source_lang,
                    target_lang=target_lang,
                )
            )


async def get_dictionary(text: str, source_lang: str, target_lang: str) -> str | None:
    """Найти перевод по значению в БД. Возвращает переведённую строку или None."""
    if not text or not text.strip():
        return None
    from db.models import AsyncSession, Dictionary

    async with AsyncSession() as session:
        result = await session.execute(
            select(Dictionary.target_entity)
            .where(
                Dictionary.source_lang == source_lang,
                Dictionary.target_lang == target_lang,
                Dictionary.source_entity == text,
            )
            .order_by(Dictionary.created_at.desc())
            .limit(1)
        )
        row = result.scalar_one_or_none()
        return row


async def get_dictionary_batch(
    texts: list[str], source_lang: str, target_lang: str
) -> dict[str, str]:
    """Вернуть словарь {исходная_строка: переведённая} для всех, что есть в БД."""
    if not texts:
        return {}
    seen = list(dict.fromkeys(t for t in texts if t and str(t).strip()))
    if not seen:
        return {}
    from db.models import AsyncSession, Dictionary

    out: dict[str, str] = {}
    async with AsyncSession() as session:
        result = await session.execute(
            select(Dictionary.source_entity, Dictionary.target_entity)
            .where(
                Dictionary.source_lang == source_lang,
                Dictionary.target_lang == target_lang,
                Dictionary.source_entity.in_(seen),
            )
            .order_by(Dictionary.created_at.desc())
        )
        # Берём последнюю запись по каждой source_entity (уже отсортировано desc)
        for row in result.all():
            src, tgt = row[0], row[1]
            if src not in out:
                out[src] = tgt
    return out


# ── DeepLTranslator ─────────────────────────────────────────────────────────────


def _deepl_target(target_lang: str) -> str:
    """Код языка для DeepL API (ru -> RU и т.д.)."""
    return DEEPL_LANG_MAP.get(target_lang, target_lang.upper())


class DeepLTranslator:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self._client = None
        if api_key:
            try:
                import deepl

                self._client = deepl.DeepLClient(api_key)
                logger.info("DeepL translator initialized")
            except ImportError:
                logger.warning("deepl package not installed. Run: pip install deepl")
            except Exception as e:
                logger.error("Failed to init DeepL: %s", e)

    @log_remote_call("deepl")
    async def translate(self, text: str, target_lang_code: str) -> str:
        """
        Перевести текст (сначала БД dictionary, затем DeepL).
        target_lang_code: ru, uk, en, lt и т.д.
        """
        if not text or not text.strip():
            return text
        if target_lang_code == TAMO_CONTENT_LANG or target_lang_code.lower() == "lt":
            return text
        cached = await get_dictionary(text, TAMO_CONTENT_LANG, target_lang_code)
        if cached:
            return cached
        if not self._client:
            return text
        try:
            result = self._client.translate_text(
                text,
                target_lang=_deepl_target(target_lang_code),
            )
            if result and result.text and result.text != text:
                await add_dictionary(
                    None, text, result.text, TAMO_CONTENT_LANG, target_lang_code
                )
            return result.text if result else text
        except Exception as e:
            logger.warning(
                "DeepL translation failed (%s→%s): %s",
                TAMO_CONTENT_LANG,
                target_lang_code,
                e,
            )
            return text

    @log_remote_call("deepl")
    def translate_batch_sync(
        self, texts: list[str], target_lang_code: str
    ) -> list[str]:
        """Синхронный батч DeepL (один запрос). Используется внутри tr_list после сбора уникальных значений."""
        if not texts or not self._client:
            return list(texts)
        if target_lang_code == TAMO_CONTENT_LANG or target_lang_code.lower() == "lt":
            return list(texts)
        try:
            results = self._client.translate_text(
                list(texts),
                target_lang=_deepl_target(target_lang_code),
                **DEEPL_OPTIONS,
            )
            if hasattr(results, "__iter__") and not isinstance(results, str):
                return [r.text for r in results]
            return [results.text] if results else list(texts)
        except Exception as e:
            logger.warning("DeepL batch translation failed: %s", e)
            return list(texts)

    async def tr_list(
        self,
        data: list[dict],
        keys: list[str],
        lang: str,
        chat_id: int | None = None,
    ) -> list[dict]:
        """
        Перевести поля keys в каждом элементе data на lang.
        Сначала проверка по значениям в БД, затем один батч DeepL для непереведённых,
        сохранение каждого перевода в БД, заполнение *_translated в записях.
        """
        if not data or not keys:
            return data
        if lang == TAMO_CONTENT_LANG or lang.lower() == "lt":
            for item in data:
                for key in keys:
                    if key in item:
                        item[f"{key}_translated"] = item[key]
            return data

        # 1) Собрать по каждому ключу список уникальных значений (порядок для маппинга)
        need_translate: dict[str, list[str]] = defaultdict(list)
        order_per_key: dict[str, list[str]] = defaultdict(list)

        for item in data:
            for key in keys:
                if key not in item:
                    continue
                val = item.get(key)
                if val is None or (isinstance(val, str) and not val.strip()):
                    continue
                s = str(val).strip()
                if not s:
                    continue
                if s not in order_per_key[key]:
                    order_per_key[key].append(s)
                need_translate[key].append(s)

        # 2) Для каждого ключа: что уже есть в БД
        cache: dict[str, str] = {}
        for key in keys:
            vals = order_per_key.get(key, [])
            if not vals:
                continue
            batch_cache = await get_dictionary_batch(vals, TAMO_CONTENT_LANG, lang)
            cache.update(batch_cache)

        # 3) Уникальные значения, которых нет в кэше — один батч в DeepL
        to_fetch = list(
            dict.fromkeys(v for v in sum(order_per_key.values(), []) if v not in cache)
        )
        if to_fetch:
            translated_list = self.translate_batch_sync(to_fetch, lang)
            for orig, tr in zip(to_fetch, translated_list):
                if tr and tr != orig:
                    cache[orig] = tr
                    await add_dictionary(chat_id, orig, tr, TAMO_CONTENT_LANG, lang)

        # 4) Заполнить *_translated в каждой записи
        for item in data:
            for key in keys:
                if key not in item:
                    continue
                val = item.get(key)
                if val is None:
                    continue
                s = str(val).strip()
                item[f"{key}_translated"] = cache.get(s, s)

        return data


# Singleton ────────────────────────────────────────────────────────────────────

_translator: DeepLTranslator | None = None


def init_translator(api_key: str) -> None:
    global _translator
    _translator = DeepLTranslator(api_key)


def get_translator() -> DeepLTranslator:
    global _translator
    if _translator is None:
        _translator = DeepLTranslator("")
    return _translator
