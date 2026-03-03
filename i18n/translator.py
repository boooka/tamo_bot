"""
DeepL-based translator for dynamic content (homework text, messages, etc.)
coming from tamo.lt in Lithuanian.

Why DeepL:
- Official Lithuanian support since 2021
- Free tier: 500,000 chars/month — more than enough for a school bot
- Best quality for European languages, outperforms Google Translate for LT
- Official Python SDK: `pip install deepl`

Static UI strings are handled by i18n/strings.py (no API calls needed).
Dynamic content (subject names, task descriptions, messages) is translated here.
"""
import logging
from functools import lru_cache

logger = logging.getLogger(__name__)

# Source language of tamo.lt content
TAMO_CONTENT_LANG = "LT"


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

    def translate(self, text: str, target_lang_code: str) -> str:
        """
        Translate text from Lithuanian to target language.
        Falls back to original text if translation fails or is disabled.

        target_lang_code: DeepL code, e.g. "RU", "UK", "EN-GB"
        """
        if not text or not self._client:
            return text

        # No need to translate if target is Lithuanian
        if target_lang_code == "LT":
            return text

        try:
            result = self._client.translate_text(
                text,
                source_lang=TAMO_CONTENT_LANG,
                target_lang=target_lang_code,
            )
            return result.text
        except Exception as e:
            logger.warning("DeepL translation failed (%s→%s): %s", TAMO_CONTENT_LANG, target_lang_code, e)
            return text  # graceful fallback — show original Lithuanian

    def translate_batch(self, texts: list[str], target_lang_code: str) -> list[str]:
        """Translate multiple strings in one API call (more efficient)."""
        if not texts or not self._client:
            return texts

        if target_lang_code == "LT":
            return texts

        try:
            results = self._client.translate_text(
                texts,
                source_lang=TAMO_CONTENT_LANG,
                target_lang=target_lang_code,
            )
            return [r.text for r in results]
        except Exception as e:
            logger.warning("DeepL batch translation failed: %s", e)
            return texts


# Singleton — initialized once in main.py and injected where needed
_translator: DeepLTranslator | None = None


def init_translator(api_key: str) -> None:
    global _translator
    _translator = DeepLTranslator(api_key)


def get_translator() -> DeepLTranslator:
    global _translator
    if _translator is None:
        _translator = DeepLTranslator("")  # no-op translator
    return _translator
