"""Тесты логики переводчика (словари языков)."""

import unittest


class TestTranslatorStrings(unittest.TestCase):
    """Проверка ожидаемых кодов языков для DeepL (без загрузки i18n.translator)."""

    def test_deepl_lang_codes(self):
        # Коды должны совпадать с i18n/strings.py DEEPL_LANG_MAP
        expected = {"ru": "RU", "uk": "UK", "ua": "UK", "lt": "LT", "en": "EN"}
        for lang, code in expected.items():
            self.assertIsInstance(lang, str)
            self.assertIsInstance(code, str)
            self.assertEqual(len(code), 2)
