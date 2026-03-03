"""
Handlers for user authentication flow.

FSM states:
    idle → awaiting_username → awaiting_password → subscribed

Commands:
    /start  — show menu
    /sub    — start subscribe flow
    /unsub  — unsubscribe
"""
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove

from db.queries import add_user, remove_user, get_user, clear_tasks, delete_message_id
from tamo.session import TamoClient

router = Router()


class AuthStates(StatesGroup):
    awaiting_username = State()
    awaiting_password = State()


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📋 Расписание сегодня")],
            [KeyboardButton(text="❌ Отписаться")],
        ],
        resize_keyboard=True,
    )


# ── /start ────────────────────────────────────────────────────────────────────

@router.message(Command("start"))
async def cmd_start(msg: Message, state: FSMContext):
    await state.clear()
    user = await get_user(msg.chat.id)
    if user:
        await msg.answer("Вы уже подписаны! Используйте меню ниже.", reply_markup=main_menu())
    else:
        await msg.answer(
            "👋 Привет! Я бот для расписания <b>tamo.lt</b>.\n\n"
            "Отправьте /sub чтобы подписаться.",
            parse_mode="HTML",
        )


# ── Subscribe flow ────────────────────────────────────────────────────────────

@router.message(Command("sub"))
async def cmd_sub(msg: Message, state: FSMContext):
    user = await get_user(msg.chat.id)
    if user:
        await msg.answer("Вы уже подписаны.", reply_markup=main_menu())
        return

    await msg.answer("Введите ваш логин от tamo.lt:", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AuthStates.awaiting_username)


@router.message(AuthStates.awaiting_username)
async def got_username(msg: Message, state: FSMContext):
    await state.update_data(username=msg.text.strip())
    await msg.answer("Теперь введите пароль:")
    await state.set_state(AuthStates.awaiting_password)


@router.message(AuthStates.awaiting_password)
async def got_password(msg: Message, state: FSMContext):
    data = await state.get_data()
    username = data["username"]
    password = msg.text.strip()

    # delete the message with password for security
    try:
        await msg.delete()
    except Exception:
        pass

    await msg.answer("⏳ Проверяю данные...")

    client = TamoClient(username, password)
    ok = await client.login()
    await client.close()

    if not ok:
        await msg.answer(
            "❌ Не удалось войти. Проверьте логин и пароль и попробуйте снова (/sub)."
        )
        await state.clear()
        return

    await add_user(msg.chat.id, username, password)
    await state.clear()
    await msg.answer(
        "✅ Вы подписаны! Расписание и домашние задания будут обновляться каждые несколько минут.",
        reply_markup=main_menu(),
    )


# ── Unsubscribe ───────────────────────────────────────────────────────────────

@router.message(Command("unsub"))
@router.message(F.text == "❌ Отписаться")
async def cmd_unsub(msg: Message, state: FSMContext):
    await state.clear()
    user = await get_user(msg.chat.id)
    if not user:
        await msg.answer("Вы не подписаны.", reply_markup=ReplyKeyboardRemove())
        return

    await remove_user(msg.chat.id)
    await clear_tasks(msg.chat.id)
    await delete_message_id(msg.chat.id)
    await msg.answer("Вы отписались. До свидания!", reply_markup=ReplyKeyboardRemove())
