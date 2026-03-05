"""
Master (admin) panel — accessible only to the user whose tamo_user matches MASTER_USER in .env.

Features:
- Statistics: registered users, messages sent/read
- Remove user by login
- Best student (most completed tasks)
"""

from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton

from config import MASTER_USER
from db.queries import (
    get_user,
    get_bot_stats,
    remove_user_by_login,
    get_best_user,
)
from i18n import t, LANG_NAMES
from handlers.auth import main_menu

router = Router()


class MasterStates(StatesGroup):
    awaiting_kick_username = State()


def _is_master(user: dict) -> bool:
    return user.get("tamo_user", "") == MASTER_USER


def master_submenu(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t(lang, "btn_stats"))],
            [KeyboardButton(text=t(lang, "btn_kick_user"))],
            [KeyboardButton(text=t(lang, "btn_best_user"))],
            [KeyboardButton(text=t(lang, "btn_back"))],
        ],
        resize_keyboard=True,
    )


# ── Open master panel ──────────────────────────────────────────────────────────


@router.message(F.text.in_({t(lang, "btn_master") for lang in LANG_NAMES}))
async def open_master_panel(msg: Message):
    user = await get_user(msg.chat.id)
    if not user or not _is_master(user):
        return  # silently ignore — button shouldn't appear for non-masters
    lang = user["lang"]
    await msg.answer(
        "⚙️ <b>Admin Panel</b>", reply_markup=master_submenu(lang), parse_mode="HTML"
    )


# ── Back ───────────────────────────────────────────────────────────────────────


@router.message(F.text.in_({t(lang, "btn_back") for lang in LANG_NAMES}))
async def go_back(msg: Message, state: FSMContext):
    await state.clear()
    user = await get_user(msg.chat.id)
    if not user:
        return
    lang = user["lang"]
    await msg.answer(t(lang, "main_menu"), reply_markup=main_menu(lang, user["tamo_user"]))


# ── Statistics ─────────────────────────────────────────────────────────────────


@router.message(F.text.in_({t(lang, "btn_stats") for lang in LANG_NAMES}))
async def show_stats(msg: Message):
    user = await get_user(msg.chat.id)
    if not user or not _is_master(user):
        return
    lang = user["lang"]
    stats = await get_bot_stats()
    lines = [
        t(lang, "stats_title"),
        "",
        t(lang, "stats_users", count=stats["users"]),
        t(lang, "stats_sent", count=stats["messages_sent"]),
        t(lang, "stats_read", count=stats["messages_read"]),
    ]
    await msg.answer("\n".join(lines), parse_mode="HTML")


# ── Remove user ────────────────────────────────────────────────────────────────


@router.message(F.text.in_({t(lang, "btn_kick_user") for lang in LANG_NAMES}))
async def ask_kick_username(msg: Message, state: FSMContext):
    user = await get_user(msg.chat.id)
    if not user or not _is_master(user):
        return
    lang = user["lang"]
    await msg.answer(t(lang, "enter_username_kick"))
    await state.set_state(MasterStates.awaiting_kick_username)


@router.message(MasterStates.awaiting_kick_username)
async def do_kick_user(msg: Message, state: FSMContext):
    await state.clear()
    user = await get_user(msg.chat.id)
    if not user or not _is_master(user):
        return
    lang = user["lang"]
    target_login = msg.text.strip()

    success = await remove_user_by_login(target_login)
    if success:
        await msg.answer(t(lang, "user_kicked", user=target_login), parse_mode="HTML")
    else:
        await msg.answer(
            t(lang, "user_not_found", user=target_login), parse_mode="HTML"
        )


# ── Best student ───────────────────────────────────────────────────────────────


@router.message(F.text.in_({t(lang, "btn_best_user") for lang in LANG_NAMES}))
async def show_best_user(msg: Message):
    user = await get_user(msg.chat.id)
    if not user or not _is_master(user):
        return
    lang = user["lang"]
    best = await get_best_user()
    lines = [t(lang, "best_user_title"), ""]
    if best:
        lines.append(
            t(
                lang,
                "best_user_result",
                user=best["tamo_user"],
                count=best["done_count"],
            )
        )
    else:
        lines.append(t(lang, "best_user_none"))
    await msg.answer("\n".join(lines), parse_mode="HTML")
