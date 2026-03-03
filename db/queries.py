import aiosqlite
from config import DB_PATH, encrypt, decrypt


# ── Users ─────────────────────────────────────────────────────────────────────

async def add_user(chat_id: int, username: str, password: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO users (chat_id, tamo_user, tamo_pass, active) VALUES (?, ?, ?, 1)",
            (chat_id, username, encrypt(password)),
        )
        await db.commit()


async def remove_user(chat_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET active = 0 WHERE chat_id = ?", (chat_id,))
        await db.commit()


async def get_user(chat_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users WHERE chat_id = ? AND active = 1", (chat_id,)) as cur:
            row = await cur.fetchone()
            if row is None:
                return None
            return {
                "chat_id": row["chat_id"],
                "tamo_user": row["tamo_user"],
                "tamo_pass": decrypt(row["tamo_pass"]),
            }


async def get_all_active_users() -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users WHERE active = 1") as cur:
            rows = await cur.fetchall()
            return [
                {"chat_id": r["chat_id"], "tamo_user": r["tamo_user"], "tamo_pass": decrypt(r["tamo_pass"])}
                for r in rows
            ]


# ── Tasks ──────────────────────────────────────────────────────────────────────

async def get_tasks(chat_id: int) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM tasks WHERE chat_id = ? ORDER BY id", (chat_id,)
        ) as cur:
            rows = await cur.fetchall()
            return [dict(r) for r in rows]


async def upsert_tasks(chat_id: int, new_tasks: list[dict]) -> bool:
    """
    Insert tasks that don't exist yet (by tamo_hash).
    Returns True if any new task was added.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        existing = set()
        async with db.execute("SELECT tamo_hash FROM tasks WHERE chat_id = ?", (chat_id,)) as cur:
            async for row in cur:
                existing.add(row[0])

        added = False
        for task in new_tasks:
            if task["tamo_hash"] not in existing:
                await db.execute(
                    "INSERT INTO tasks (chat_id, subject, text, due_date, tamo_hash) VALUES (?, ?, ?, ?, ?)",
                    (chat_id, task["subject"], task["text"], task.get("due_date"), task["tamo_hash"]),
                )
                added = True

        await db.commit()
        return added


async def toggle_task_done(task_id: int) -> bool:
    """Flip done status. Returns new done value."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT done FROM tasks WHERE id = ?", (task_id,)) as cur:
            row = await cur.fetchone()
            if row is None:
                return False
            new_done = 0 if row[0] else 1
        await db.execute("UPDATE tasks SET done = ? WHERE id = ?", (new_done, task_id))
        await db.commit()
        return bool(new_done)


async def clear_tasks(chat_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM tasks WHERE chat_id = ?", (chat_id,))
        await db.commit()


# ── Schedule message ───────────────────────────────────────────────────────────

async def save_message_id(chat_id: int, message_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO schedule_messages (chat_id, message_id, updated_at) VALUES (?, ?, datetime('now'))",
            (chat_id, message_id),
        )
        await db.commit()


async def get_message_id(chat_id: int) -> int | None:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT message_id FROM schedule_messages WHERE chat_id = ?", (chat_id,)
        ) as cur:
            row = await cur.fetchone()
            return row[0] if row else None


async def delete_message_id(chat_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM schedule_messages WHERE chat_id = ?", (chat_id,))
        await db.commit()
