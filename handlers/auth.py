"""
Auth handlers: /start, /sub, /unsub, language selection.
"""

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message,
    ReplyKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardRemove,
)

from config import MASTER_USER
from db.queries import (
    add_user,
    remove_user,
    get_user,
    update_telegram_username,
    clear_tasks,
    delete_message_id,
    set_user_lang,
    set_user_silent,
)
from i18n import t, LANG_NAMES, DEFAULT_LANG
from tamo.session import TamoClient

router = Router()


class AuthStates(StatesGroup):
    awaiting_username = State()
    awaiting_password = State()


def main_menu(lang: str, telegram_username: str | None = None) -> ReplyKeyboardMarkup:
    """Главное меню: Домашка, Еще…; кнопка админки — если telegram_username совпадает с MASTER_USER."""
    is_master = (
        bool(MASTER_USER)
        and bool(telegram_username)
        and str(telegram_username).strip().lower() == str(MASTER_USER).strip().lower()
    )
    rows = [
        [
            KeyboardButton(text=t(lang, "btn_homework_short")),
            KeyboardButton(text=t(lang, "btn_schedule")),
        ],
        [KeyboardButton(text=t(lang, "btn_more"))],
    ]
    if is_master:
        rows.append([KeyboardButton(text=t(lang, "btn_master"))])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def more_menu(lang: str) -> ReplyKeyboardMarkup:
    """Еще…: Дневник, Сообщения, Справочно, Настройки"""
    rows = [
        [
            KeyboardButton(text=t(lang, "btn_diary")),
            KeyboardButton(text=t(lang, "btn_messages")),
        ],
        [
            KeyboardButton(text=t(lang, "btn_reference")),
            KeyboardButton(text=t(lang, "btn_settings")),
        ],
        [KeyboardButton(text=t(lang, "btn_back"))],
    ]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def reference_menu(lang: str) -> ReplyKeyboardMarkup:
    """Справочно: Расписание, Уроки, Контрольные"""
    rows = [
        [
            KeyboardButton(text=t(lang, "btn_lessons")),
            KeyboardButton(text=t(lang, "btn_exams")),
        ],
        [KeyboardButton(text=t(lang, "btn_back"))],
    ]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def settings_menu(lang: str, silent: bool) -> ReplyKeyboardMarkup:
    """Настройки: Язык, Отписаться, Тишина/Проснуться, Другая дата"""
    silent_btn = t(lang, "btn_wake") if silent else t(lang, "btn_silent")
    rows = [
        [
            KeyboardButton(text=t(lang, "btn_language")),
            KeyboardButton(text=t(lang, "btn_unsub")),
        ],
        [KeyboardButton(text=silent_btn)],
        [KeyboardButton(text=t(lang, "btn_other_date"))],
        [KeyboardButton(text=t(lang, "btn_back"))],
    ]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def unsubscribed_menu(lang: str) -> ReplyKeyboardMarkup:
    """Меню после отписки: только Язык и Подписаться."""
    rows = [
        [KeyboardButton(text=t(lang, "btn_language"))],
        [KeyboardButton(text=t(lang, "btn_subscribe"))],
    ]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def lang_menu() -> ReplyKeyboardMarkup:
    buttons = [[KeyboardButton(text=name)] for name in LANG_NAMES.values()]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)


# ── /start ─────────────────────────────────────────────────────────────────────


@router.message(Command("start"))
async def cmd_start(msg: Message, state: FSMContext):
    await state.clear()
    user = await get_user(msg.chat.id)
    if user:
        await state.update_data(menu="main")
        await msg.answer(
            t(user["lang"], "already_subscribed"),
            reply_markup=main_menu(user["lang"], user.get("telegram_username")),
        )
    else:
        # Не подписан: показываем приветствие и минимальное меню (Язык / Подписаться)
        await msg.answer(
            t(DEFAULT_LANG, "welcome"),
            parse_mode="HTML",
            reply_markup=unsubscribed_menu(DEFAULT_LANG),
        )


# ── Subscribe ──────────────────────────────────────────────────────────────────


@router.message(Command("sub"))
async def cmd_sub(msg: Message, state: FSMContext):
    user = await get_user(msg.chat.id)
    if user:
        telegram_username = (msg.from_user and getattr(msg.from_user, "username", None)) or None
        await update_telegram_username(msg.chat.id, telegram_username)
        user["telegram_username"] = telegram_username
        await state.update_data(menu="main")
        await msg.answer(
            t(user["lang"], "already_subscribed"),
            reply_markup=main_menu(user["lang"], user.get("telegram_username")),
        )
        return
    await msg.answer(t(DEFAULT_LANG, "enter_login"), reply_markup=ReplyKeyboardRemove())
    await state.set_state(AuthStates.awaiting_username)


@router.message(AuthStates.awaiting_username)
async def got_username(msg: Message, state: FSMContext):
    await state.update_data(username=msg.text.strip())
    await msg.answer(t(DEFAULT_LANG, "enter_password"))
    await state.set_state(AuthStates.awaiting_password)


@router.message(AuthStates.awaiting_password)
async def got_password(msg: Message, state: FSMContext):
    data = await state.get_data()
    username = data["username"]
    password = msg.text.strip()
    try:
        await msg.delete()
    except Exception:
        pass

    await msg.answer(t(DEFAULT_LANG, "checking_creds"))

    client = TamoClient(username, password)
    ok = await client.login()
    await client.close()
    if not ok:
        await msg.answer(t(DEFAULT_LANG, "auth_fail"))
        await state.clear()
        return

    telegram_username = (msg.from_user and getattr(msg.from_user, "username", None)) or None
    await add_user(
        msg.chat.id, username, password, DEFAULT_LANG, telegram_username=telegram_username
    )
    await state.clear()
    await state.update_data(menu="main")
    await msg.answer(
        t(DEFAULT_LANG, "auth_ok"),
        reply_markup=main_menu(DEFAULT_LANG, telegram_username),
    )


# ── Unsubscribe ────────────────────────────────────────────────────────────────


@router.message(Command("unsub"))
async def cmd_unsub_command(msg: Message, state: FSMContext):
    await _do_unsub(msg, state)


async def _do_unsub(msg: Message, state: FSMContext):
    await state.clear()
    user = await get_user(msg.chat.id)
    if not user:
        await msg.answer(
            t(DEFAULT_LANG, "already_not_subscribed"),
            reply_markup=unsubscribed_menu(DEFAULT_LANG),
        )
        return
    lang = user["lang"]
    await remove_user(msg.chat.id)
    await clear_tasks(msg.chat.id)
    await delete_message_id(msg.chat.id)
    await msg.answer(t(lang, "unsubscribed"), reply_markup=unsubscribed_menu(lang))


# ── Language selection ─────────────────────────────────────────────────────────


@router.message(F.text.in_({t(lang, "btn_language") for lang in LANG_NAMES}))
async def show_language_menu(msg: Message):
    user = await get_user(msg.chat.id)
    lang = user["lang"] if user else DEFAULT_LANG
    await msg.answer(t(lang, "choose_language"), reply_markup=lang_menu())


@router.message(F.text.in_(set(LANG_NAMES.values())))
async def set_language(msg: Message):
    # find lang code by display name
    lang_code = next((k for k, v in LANG_NAMES.items() if v == msg.text), None)
    if not lang_code:
        return
    user = await get_user(msg.chat.id)
    if not user:
        await msg.answer(t(DEFAULT_LANG, "not_subscribed"))
        return
    await set_user_lang(msg.chat.id, lang_code)
    user["lang"] = lang_code
    await msg.answer(
        t(lang_code, "language_set"),
        reply_markup=main_menu(lang_code, user.get("telegram_username")),
    )


# ── Unsub button (language-aware) ──────────────────────────────────────────────


@router.message(F.text.in_({t(lang, "btn_unsub") for lang in LANG_NAMES}))
async def btn_unsub(msg: Message, state: FSMContext):
    await _do_unsub(msg, state)


@router.message(F.text.in_({t(lang, "btn_subscribe") for lang in LANG_NAMES}))
async def btn_subscribe(msg: Message, state: FSMContext):
    # Кнопка «Подписаться» для неподписанных — просто вызывает /sub логику
    await cmd_sub(msg, state)


# ── Подменю: Еще…, Справочно, Настройки, Назад ──────────────────────────────────


@router.message(F.text.in_({t(lang, "btn_more") for lang in LANG_NAMES}))
async def btn_more(msg: Message, state: FSMContext):
    user = await get_user(msg.chat.id)
    if not user:
        await msg.answer(t(DEFAULT_LANG, "not_subscribed"))
        return
    await state.update_data(menu="more")
    await msg.answer(t(user["lang"], "btn_more"), reply_markup=more_menu(user["lang"]))


@router.message(F.text.in_({t(lang, "btn_reference") for lang in LANG_NAMES}))
async def btn_reference(msg: Message, state: FSMContext):
    user = await get_user(msg.chat.id)
    if not user:
        await msg.answer(t(DEFAULT_LANG, "not_subscribed"))
        return
    await state.update_data(menu="reference")
    await msg.answer(
        t(user["lang"], "btn_reference"),
        reply_markup=reference_menu(user["lang"]),
    )


@router.message(F.text.in_({t(lang, "btn_settings") for lang in LANG_NAMES}))
async def btn_settings(msg: Message, state: FSMContext):
    user = await get_user(msg.chat.id)
    if not user:
        await msg.answer(t(DEFAULT_LANG, "not_subscribed"))
        return
    await state.update_data(menu="settings")
    silent = bool(user.get("silent", 0))
    await msg.answer(
        t(user["lang"], "btn_settings"),
        reply_markup=settings_menu(user["lang"], silent),
    )


@router.message(F.text.in_({t(lang, "btn_back") for lang in LANG_NAMES}))
async def btn_back(msg: Message, state: FSMContext):
    user = await get_user(msg.chat.id)
    if not user:
        await msg.answer(t(DEFAULT_LANG, "not_subscribed"))
        return
    data = await state.get_data()
    menu = data.get("menu", "main")
    lang = user["lang"]
    telegram_username = user.get("telegram_username")
    if menu in ("reference", "settings"):
        await state.update_data(menu="more")
        await msg.answer(t(lang, "btn_more"), reply_markup=more_menu(lang))
    else:
        await state.update_data(menu="main")
        await msg.answer(
            t(lang, "main_menu"),
            reply_markup=main_menu(lang, telegram_username),
        )


@router.message(F.text.in_({t(lang, "btn_silent") for lang in LANG_NAMES}))
async def btn_silent(msg: Message):
    user = await get_user(msg.chat.id)
    if not user:
        return
    await set_user_silent(msg.chat.id, True)
    await msg.answer(
        t(user["lang"], "silent_on"),
        reply_markup=settings_menu(user["lang"], silent=True),
    )


@router.message(F.text.in_({t(lang, "btn_wake") for lang in LANG_NAMES}))
async def btn_wake(msg: Message):
    user = await get_user(msg.chat.id)
    if not user:
        return
    await set_user_silent(msg.chat.id, False)
    await msg.answer(
        t(user["lang"], "silent_off"),
        reply_markup=settings_menu(user["lang"], silent=False),
    )


# «Другая дата» обрабатывается в schedule (календарь + домашка на дату)
