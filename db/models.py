import aiosqlite
from config import DB_PATH

CREATE_USERS = """
CREATE TABLE IF NOT EXISTS users (
    chat_id     INTEGER PRIMARY KEY,
    tamo_user   TEXT NOT NULL,
    tamo_pass   TEXT NOT NULL,   -- encrypted via Fernet
    active      INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT DEFAULT (datetime('now'))
);
"""

# tasks fetched from tamo (домашние задания / задания на уроке)
CREATE_TASKS = """
CREATE TABLE IF NOT EXISTS tasks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id     INTEGER NOT NULL,
    subject     TEXT NOT NULL,
    text        TEXT NOT NULL,
    due_date    TEXT,
    done        INTEGER NOT NULL DEFAULT 0,
    tamo_hash   TEXT NOT NULL,        -- hash(subject+text+due_date) for dedup
    created_at  TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (chat_id) REFERENCES users(chat_id)
);
"""

# stores the single schedule message_id per user (for edit_message)
CREATE_MESSAGES = """
CREATE TABLE IF NOT EXISTS schedule_messages (
    chat_id     INTEGER PRIMARY KEY,
    message_id  INTEGER NOT NULL,
    updated_at  TEXT DEFAULT (datetime('now'))
);
"""


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(CREATE_USERS)
        await db.execute(CREATE_TASKS)
        await db.execute(CREATE_MESSAGES)
        await db.commit()
