import aiosqlite
from config import DB_PATH, encrypt, decrypt

# ── Users ──────────────────────────────────────────────────────────────────────

async def add_user(chat_id: int, username: str, password: str, lang: str = "ru") -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO users (chat_id, tamo_user, tamo_pass, lang, active) VALUES (?, ?, ?, ?, 1)",
            (chat_id, username, encrypt(password), lang),
        )
        await db.commit()


async def remove_user(chat_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET active = 0 WHERE chat_id = ?", (chat_id,))
        await db.commit()


async def remove_user_by_login(tamo_user: str) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT chat_id FROM users WHERE tamo_user = ? AND active = 1", (tamo_user,)) as cur:
            row = await cur.fetchone()
        if row is None:
            return False
        await db.execute("UPDATE users SET active = 0 WHERE tamo_user = ?", (tamo_user,))
        await db.commit()
        return True


async def get_user(chat_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users WHERE chat_id = ? AND active = 1", (chat_id,)) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        return {"chat_id": row["chat_id"], "tamo_user": row["tamo_user"],
                "tamo_pass": decrypt(row["tamo_pass"]), "lang": row["lang"]}


async def get_user_by_login(tamo_user: str) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users WHERE tamo_user = ? AND active = 1", (tamo_user,)) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        return {"chat_id": row["chat_id"], "tamo_user": row["tamo_user"],
                "tamo_pass": decrypt(row["tamo_pass"]), "lang": row["lang"]}


async def set_user_lang(chat_id: int, lang: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET lang = ? WHERE chat_id = ?", (lang, chat_id))
        await db.commit()


async def get_all_active_users() -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users WHERE active = 1") as cur:
            rows = await cur.fetchall()
        return [{"chat_id": r["chat_id"], "tamo_user": r["tamo_user"],
                 "tamo_pass": decrypt(r["tamo_pass"]), "lang": r["lang"]} for r in rows]


async def count_active_users() -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM users WHERE active = 1") as cur:
            row = await cur.fetchone()
        return row[0] if row else 0


# ── Tasks (Homework) ───────────────────────────────────────────────────────────

async def get_tasks(chat_id: int) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM tasks WHERE chat_id = ? ORDER BY due_date, id", (chat_id,)) as cur:
            rows = await cur.fetchall()
        return [dict(r) for r in rows]


async def upsert_tasks(chat_id: int, new_tasks: list[dict]) -> list[dict]:
    """Insert new tasks. Returns list of newly added tasks."""
    async with aiosqlite.connect(DB_PATH) as db:
        existing = set()
        async with db.execute("SELECT tamo_hash FROM tasks WHERE chat_id = ?", (chat_id,)) as cur:
            async for row in cur:
                existing.add(row[0])
        added = []
        for task in new_tasks:
            if task["tamo_hash"] not in existing:
                await db.execute(
                    "INSERT INTO tasks (chat_id, subject, text, due_date, tamo_hash) VALUES (?, ?, ?, ?, ?)",
                    (chat_id, task["subject"], task["text"], task.get("due_date"), task["tamo_hash"]),
                )
                added.append(task)
        await db.commit()
        return added


async def toggle_task_done(task_id: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT done FROM tasks WHERE id = ?", (task_id,)) as cur:
            row = await cur.fetchone()
        if row is None:
            return False
        new_done = 0 if row[0] else 1
        await db.execute("UPDATE tasks SET done = ? WHERE id = ?", (new_done, task_id))
        await db.commit()
        return bool(new_done)


async def count_done_tasks(chat_id: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM tasks WHERE chat_id = ? AND done = 1", (chat_id,)) as cur:
            row = await cur.fetchone()
        return row[0] if row else 0


async def get_best_user() -> dict | None:
    """Return user with most done tasks."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        query = """
            SELECT u.tamo_user, COUNT(t.id) as done_count
            FROM tasks t
            JOIN users u ON t.chat_id = u.chat_id
            WHERE t.done = 1 AND u.active = 1
            GROUP BY t.chat_id
            ORDER BY done_count DESC
            LIMIT 1
        """
        async with db.execute(query) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        return {"tamo_user": row["tamo_user"], "done_count": row["done_count"]}


async def clear_tasks(chat_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM tasks WHERE chat_id = ?", (chat_id,))
        await db.commit()


# ── Grades (Diary) ─────────────────────────────────────────────────────────────

async def get_grades(chat_id: int) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM grades WHERE chat_id = ? ORDER BY grade_date DESC, id DESC LIMIT 50", (chat_id,)
        ) as cur:
            rows = await cur.fetchall()
        return [dict(r) for r in rows]


async def upsert_grades(chat_id: int, new_grades: list[dict]) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        existing = set()
        async with db.execute("SELECT tamo_hash FROM grades WHERE chat_id = ?", (chat_id,)) as cur:
            async for row in cur:
                existing.add(row[0])
        added = []
        for g in new_grades:
            if g["tamo_hash"] not in existing:
                await db.execute(
                    "INSERT INTO grades (chat_id, subject, grade, grade_date, description, tamo_hash) VALUES (?, ?, ?, ?, ?, ?)",
                    (chat_id, g["subject"], g["grade"], g.get("grade_date"), g.get("description"), g["tamo_hash"]),
                )
                added.append(g)
        await db.commit()
        return added


# ── Exams ──────────────────────────────────────────────────────────────────────

async def get_exams(chat_id: int) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM exams WHERE chat_id = ? ORDER BY exam_date", (chat_id,)
        ) as cur:
            rows = await cur.fetchall()
        return [dict(r) for r in rows]


async def upsert_exams(chat_id: int, new_exams: list[dict]) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        existing = set()
        async with db.execute("SELECT tamo_hash FROM exams WHERE chat_id = ?", (chat_id,)) as cur:
            async for row in cur:
                existing.add(row[0])
        added = []
        for e in new_exams:
            if e["tamo_hash"] not in existing:
                await db.execute(
                    "INSERT INTO exams (chat_id, subject, exam_date, description, tamo_hash) VALUES (?, ?, ?, ?, ?)",
                    (chat_id, e["subject"], e.get("exam_date"), e.get("description"), e["tamo_hash"]),
                )
                added.append(e)
        await db.commit()
        return added


# ── Tamo Messages ──────────────────────────────────────────────────────────────

async def get_tamo_messages(chat_id: int) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM tamo_messages WHERE chat_id = ? ORDER BY sent_at DESC LIMIT 20", (chat_id,)
        ) as cur:
            rows = await cur.fetchall()
        return [dict(r) for r in rows]


async def upsert_tamo_messages(chat_id: int, new_msgs: list[dict]) -> list[dict]:
    """Returns list of newly added messages (for push notifications)."""
    async with aiosqlite.connect(DB_PATH) as db:
        existing = set()
        async with db.execute("SELECT tamo_hash FROM tamo_messages WHERE chat_id = ?", (chat_id,)) as cur:
            async for row in cur:
                existing.add(row[0])
        added = []
        for m in new_msgs:
            if m["tamo_hash"] not in existing:
                await db.execute(
                    "INSERT INTO tamo_messages (chat_id, sender, subject, body, sent_at, tamo_hash) VALUES (?, ?, ?, ?, ?, ?)",
                    (chat_id, m["sender"], m.get("subject"), m["body"], m.get("sent_at"), m["tamo_hash"]),
                )
                added.append(m)
        await db.commit()
        return added


async def mark_messages_read(chat_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE tamo_messages SET is_read = 1 WHERE chat_id = ?", (chat_id,))
        await db.commit()


async def count_all_tamo_messages() -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM tamo_messages") as cur:
            row = await cur.fetchone()
        return row[0] if row else 0


async def count_read_tamo_messages() -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM tamo_messages WHERE is_read = 1") as cur:
            row = await cur.fetchone()
        return row[0] if row else 0


# ── Schedule message (for edit_message) ───────────────────────────────────────

async def save_message_id(chat_id: int, message_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO schedule_messages (chat_id, message_id, updated_at) VALUES (?, ?, datetime('now'))",
            (chat_id, message_id),
        )
        await db.commit()


async def get_message_id(chat_id: int) -> int | None:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT message_id FROM schedule_messages WHERE chat_id = ?", (chat_id,)) as cur:
            row = await cur.fetchone()
        return row[0] if row else None


async def delete_message_id(chat_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM schedule_messages WHERE chat_id = ?", (chat_id,))
        await db.commit()


# ── Bot stats ──────────────────────────────────────────────────────────────────

async def increment_messages_sent(count: int = 1) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE bot_stats SET messages_sent = messages_sent + ? WHERE id = 1", (count,))
        await db.commit()


async def get_bot_stats() -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM bot_stats WHERE id = 1") as cur:
            row = await cur.fetchone()
        if row is None:
            return {"messages_sent": 0, "messages_read": 0}
        return {
            "messages_sent": row["messages_sent"],
            "messages_read": await count_read_tamo_messages(),
            "users": await count_active_users(),
        }
