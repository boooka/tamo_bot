"""
Декораторы логирования для всех удалённых вызовов (Telegram API, Tamo API, DeepL).
Логируют: имя вызова, аргументы (без секретов), результат/исключение, длительность.
"""

import functools
import inspect
import logging
import time
from typing import Any, Callable, TypeVar

logger = logging.getLogger(__name__)

F = TypeVar("F", bound=Callable[..., Any])

# Поля, которые не логируем (секреты)
_SENSITIVE = {"password", "tamo_pass", "api_key", "token"}


def _safe_repr(args: tuple, kwargs: dict) -> str:
    """Краткое представление аргументов без чувствительных данных."""
    parts = []
    for i, a in enumerate(args):
        if isinstance(a, (str, int, float, bool)) and len(str(a)) < 80:
            parts.append(repr(a))
        else:
            parts.append(f"<{type(a).__name__}>")
    for k, v in kwargs.items():
        if k.lower() in _SENSITIVE:
            parts.append(f"{k}=***")
        elif isinstance(v, (str, int, float, bool)) and len(str(v)) < 60:
            parts.append(f"{k}={repr(v)}")
        else:
            parts.append(f"{k}=<{type(v).__name__}>")
    return ", ".join(parts)


def log_remote_call(scope: str = "remote"):
    """
    Декоратор для логирования удалённых вызовов.
    scope: "telegram" | "tamo" | "deepl" | "remote"
    """

    def decorator(func: F) -> F:
        name = f"{scope}.{func.__module__.split('.')[-1]}.{func.__qualname__}"

        @functools.wraps(func)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            start = time.perf_counter()
            try:
                result = await func(*args, **kwargs)
                elapsed = time.perf_counter() - start
                logger.info(
                    "remote_call ok | %s | %.3fs | args=%s",
                    name,
                    elapsed,
                    _safe_repr(args, kwargs, )[:200] + " | result=" + repr(result),
                )
                return result
            except Exception as e:
                elapsed = time.perf_counter() - start
                logger.warning(
                    "remote_call error | %s | %.3fs | %s",
                    name,
                    elapsed,
                    type(e).__name__,
                    str(e),
                    exc_info=True,
                )
                raise

        @functools.wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            start = time.perf_counter()
            try:
                result = func(*args, **kwargs)
                elapsed = time.perf_counter() - start
                logger.info(
                    "remote_call ok | %s | %.3fs | args=%s",
                    name,
                    elapsed,
                    _safe_repr(args, kwargs)[:200],
                )
                return result
            except Exception as e:
                elapsed = time.perf_counter() - start
                logger.warning(
                    "remote_call error | %s | %.3fs | %s",
                    name,
                    elapsed,
                    type(e).__name__,
                    str(e),
                    exc_info=True,
                )
                raise

        if inspect.iscoroutinefunction(func):
            return async_wrapper  # type: ignore[return-value]
        return sync_wrapper  # type: ignore[return-value]

    return decorator
