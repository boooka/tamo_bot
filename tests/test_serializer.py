"""Тесты сериализаторов и преобразования данных из Tamo API."""

import unittest

from handlers.serializer import _fmt_date, _hash, homework_from_tamo_raw


class TestSerializer(unittest.TestCase):
    def test_fmt_date(self):
        self.assertIsNone(_fmt_date(None))
        self.assertEqual(_fmt_date({"y": 2025, "m": 3, "d": 5}), "2025-03-05")
        self.assertIsNone(_fmt_date({}))

    def test_hash(self):
        h = _hash("a", "b", "c")
        self.assertIsInstance(h, str)
        self.assertEqual(len(h), 32)

    def test_homework_from_tamo_raw_empty(self):
        self.assertEqual(homework_from_tamo_raw([]), [])

    def test_homework_from_tamo_raw(self):
        raw = [
            {
                "dalykas": "Matematika",
                "namu darbas": "Užduotis 1",
                "atlikimo data": {"y": 2025, "m": 3, "d": 10},
            },
        ]
        result = homework_from_tamo_raw(raw)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["subject"], "Matematika")
        self.assertEqual(result[0]["text"], "Užduotis 1")
        self.assertEqual(result[0]["due_date"], "2025-03-10")
        self.assertIn("tamo_hash", result[0])

    def test_homework_from_tamo_raw_alt_keys(self):
        raw = [{"dalykas": "A", "namu_darbas": "B", "due_date": None}]
        result = homework_from_tamo_raw(raw)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["subject"], "A")
        self.assertEqual(result[0]["text"], "B")
