"""
Автоудаление пар «ответ бота + запрос пользователя» для ответов «нет данных».
Через 3 сек обе удаляются; при новом действии пользователя в этом чате — сразу.
"""

import asyncio
import logging
from typing import TYPE_CHECKING

from aiogram import BaseMiddleware

if TYPE_CHECKING:
    from aiogram import Bot

logger = logging.getLogger(__name__)

# chat_id -> (bot_message_id, user_message_id, task)
_pending: dict[int, tuple[int, int, asyncio.Task]] = {}
_AUTO_DELETE_DELAY = 3.0


async def _delete_pair(bot: "Bot", chat_id: int, bot_msg_id: int, user_msg_id: int) -> None:
    """Удаляет сообщение бота и сообщение пользователя. Ошибки игнорируем."""
    try:
        await bot.delete_message(chat_id, bot_msg_id)
    except Exception as e:
        logger.debug("Auto-delete bot message: %s", e)
    try:
        await bot.delete_message(chat_id, user_msg_id)
    except Exception as e:
        logger.debug("Auto-delete user message: %s", e)


def schedule_auto_delete(
    bot: "Bot", chat_id: int, bot_message_id: int, user_message_id: int
) -> None:
    """
    Запланировать удаление пары сообщений через 3 сек.
    Если уже есть отложенное удаление в этом чате — отменяем его и планируем новое.
    """
    if chat_id in _pending:
        old_bot_id, old_user_id, old_task = _pending.pop(chat_id)
        old_task.cancel()
        try:
            old_task.result()
        except (asyncio.CancelledError, Exception):
            pass

    async def _job() -> None:
        await asyncio.sleep(_AUTO_DELETE_DELAY)
        if _pending.pop(chat_id, None) is None:
            return  # уже отменено (пользователь нажал другую кнопку)
        await _delete_pair(bot, chat_id, bot_message_id, user_message_id)

    task = asyncio.create_task(_job())
    _pending[chat_id] = (bot_message_id, user_message_id, task)


async def cancel_and_delete_now(bot: "Bot", chat_id: int) -> None:
    """
    Если в этом чате запланировано автоудаление — отменить таймер и удалить пару сразу.
    Вызывать при любом новом сообщении/колбеке от пользователя.
    """
    if chat_id not in _pending:
        return
    bot_msg_id, user_msg_id, task = _pending.pop(chat_id)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    except Exception:
        pass
    await _delete_pair(bot, chat_id, bot_msg_id, user_msg_id)


def get_chat_id_from_event(event) -> int | None:
    """Извлечь chat_id из Message или CallbackQuery."""
    if hasattr(event, "chat") and event.chat:
        return event.chat.id
    if hasattr(event, "message") and event.message and event.message.chat:
        return event.message.chat.id
    return None


class AutoDeleteMiddleware(BaseMiddleware):
    """При новом сообщении/колбеке отменяет отложенное автоудаление и удаляет пару сразу."""

    async def __call__(self, handler, event, data):
        bot = getattr(event, "bot", None)
        chat_id = get_chat_id_from_event(event)
        if bot and chat_id is not None:
            await cancel_and_delete_now(bot, chat_id)
        return await handler(event, data)
