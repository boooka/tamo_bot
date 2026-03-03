import aiosqlite
from config import DB_PATH

CREATE_USERS = """
CREATE TABLE IF NOT EXISTS users (
    chat_id     INTEGER PRIMARY KEY,
    tamo_user   TEXT NOT NULL,
    tamo_pass   TEXT NOT NULL,
    tamo_raw    TEXT NOT NULL DEFAULT '',
    lang        TEXT NOT NULL DEFAULT 'ru',
    active      INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT DEFAULT (datetime('now'))
);
"""

CREATE_TASKS = """
CREATE TABLE IF NOT EXISTS tasks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id     INTEGER NOT NULL,
    subject     TEXT NOT NULL,
    text        TEXT NOT NULL,
    due_date    TEXT,
    done        INTEGER NOT NULL DEFAULT 0,
    tamo_hash   TEXT NOT NULL,
    created_at  TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (chat_id) REFERENCES users(chat_id)
);
"""

CREATE_GRADES = """
CREATE TABLE IF NOT EXISTS grades (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id     INTEGER NOT NULL,
    subject     TEXT NOT NULL,
    grade       TEXT NOT NULL,
    grade_date  TEXT,
    description TEXT,
    tamo_hash   TEXT NOT NULL,
    created_at  TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (chat_id) REFERENCES users(chat_id)
);
"""

CREATE_EXAMS = """
CREATE TABLE IF NOT EXISTS exams (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id     INTEGER NOT NULL,
    subject     TEXT NOT NULL,
    exam_date   TEXT,
    description TEXT,
    tamo_hash   TEXT NOT NULL,
    created_at  TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (chat_id) REFERENCES users(chat_id)
);
"""

CREATE_TAMO_MESSAGES = """
CREATE TABLE IF NOT EXISTS tamo_messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id     INTEGER NOT NULL,
    sender      TEXT NOT NULL,
    subject     TEXT,
    body        TEXT NOT NULL,
    sent_at     TEXT,
    tamo_hash   TEXT NOT NULL,
    is_read     INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (chat_id) REFERENCES users(chat_id)
);
"""

CREATE_SCHEDULE_MESSAGES = """
CREATE TABLE IF NOT EXISTS schedule_messages (
    chat_id     INTEGER PRIMARY KEY,
    message_id  INTEGER NOT NULL,
    updated_at  TEXT DEFAULT (datetime('now'))
);
"""

CREATE_BOT_STATS = """
CREATE TABLE IF NOT EXISTS bot_stats (
    id              INTEGER PRIMARY KEY CHECK (id = 1),
    messages_sent   INTEGER NOT NULL DEFAULT 0,
    messages_read   INTEGER NOT NULL DEFAULT 0
);
"""

INSERT_DEFAULT_STATS = """
INSERT OR IGNORE INTO bot_stats (id, messages_sent, messages_read) VALUES (1, 0, 0);
"""


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(CREATE_USERS)
        await db.execute(CREATE_TASKS)
        await db.execute(CREATE_GRADES)
        await db.execute(CREATE_EXAMS)
        await db.execute(CREATE_TAMO_MESSAGES)
        await db.execute(CREATE_SCHEDULE_MESSAGES)
        await db.execute(CREATE_BOT_STATS)
        await db.execute(INSERT_DEFAULT_STATS)
        await db.commit()
