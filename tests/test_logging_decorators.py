"""Тесты декораторов логирования удалённых вызовов."""

import asyncio
import unittest

from utils.logging_decorators import log_remote_call


@log_remote_call("test")
def sync_func(x: int) -> int:
    return x + 1


@log_remote_call("test")
async def async_func(x: int) -> int:
    await asyncio.sleep(0)
    return x + 1


class TestLoggingDecorators(unittest.TestCase):
    def test_sync_decorator(self):
        self.assertEqual(sync_func(1), 2)

    def test_async_decorator(self):
        self.assertEqual(asyncio.run(async_func(1)), 2)
