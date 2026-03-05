from i18n import LANG_NAMES
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    ForeignKey,
    Integer,
    Text,
    func,
    text,
)
from sqlalchemy.ext.asyncio import (
    AsyncAttrs,
    AsyncEngine,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, relationship

from config import DB_PATH

# ── Engine & session factory ───────────────────────────────────────────────────

engine: AsyncEngine = create_async_engine(f"sqlite+aiosqlite:///{DB_PATH}", echo=False)

AsyncSession = async_sessionmaker(engine, expire_on_commit=False)


# ── Base ───────────────────────────────────────────────────────────────────────


class Base(AsyncAttrs, DeclarativeBase):
    pass


# ── Models ─────────────────────────────────────────────────────────────────────


class User(Base):
    __tablename__ = "users"

    chat_id = Column(BigInteger, primary_key=True)
    telegram_username = Column(Text, nullable=True)  # @username из профиля Telegram для проверки админа
    tamo_user = Column(Text, nullable=False)
    tamo_pass = Column(Text, nullable=False)  # Fernet-encrypted
    tamo_raw = Column(Text, nullable=False, default="")
    lang = Column(Text, nullable=False, default="ru")
    active = Column(Integer, nullable=False, default=1)
    silent = Column(Integer, nullable=False, default=0)  # 1 = автообновления отключены (Тишина)
    created_at = Column(Text, server_default=func.datetime("now"))

    tasks = relationship("Task", back_populates="user", cascade="all, delete-orphan")
    grades = relationship("Grade", back_populates="user", cascade="all, delete-orphan")
    exams = relationship("Exam", back_populates="user", cascade="all, delete-orphan")
    tamo_messages = relationship(
        "TamoMessage", back_populates="user", cascade="all, delete-orphan"
    )
    schedule_message = relationship(
        "ScheduleMessage",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )


class Task(Base):
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chat_id = Column(
        BigInteger, ForeignKey("users.chat_id", ondelete="CASCADE"), nullable=False
    )
    subject = Column(Text, nullable=False)
    text = Column(Text, nullable=False)
    due_date = Column(Text)
    done = Column(Integer, nullable=False, default=0)
    tamo_hash = Column(Text, nullable=False)
    created_at = Column(Text, server_default=func.datetime("now"))

    user = relationship("User", back_populates="tasks")


class Grade(Base):
    __tablename__ = "grades"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chat_id = Column(
        BigInteger, ForeignKey("users.chat_id", ondelete="CASCADE"), nullable=False
    )
    subject = Column(Text, nullable=False)
    topic = Column(Text, nullable=True)  # тема урока
    grade = Column(Text, nullable=False)
    grade_date = Column(Text, nullable=True)  # дата, к которой относится оценка
    description = Column(Text, nullable=True)
    teacher = Column(Text, nullable=True)
    tamo_hash = Column(Text, nullable=False)
    created_at = Column(Text, server_default=func.datetime("now"))

    user = relationship("User", back_populates="grades")


class Exam(Base):
    __tablename__ = "exams"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chat_id = Column(
        BigInteger, ForeignKey("users.chat_id", ondelete="CASCADE"), nullable=False
    )
    subject = Column(Text, nullable=False)
    exam_date = Column(Text)
    description = Column(Text)
    tamo_hash = Column(Text, nullable=False)
    created_at = Column(Text, server_default=func.datetime("now"))

    user = relationship("User", back_populates="exams")


class TamoMessage(Base):
    __tablename__ = "tamo_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chat_id = Column(
        BigInteger, ForeignKey("users.chat_id", ondelete="CASCADE"), nullable=False
    )
    sender = Column(Text, nullable=False)
    subject = Column(Text)
    body = Column(Text, nullable=False)
    sent_at = Column(Text)
    tamo_hash = Column(Text, nullable=False)
    is_read = Column(Integer, nullable=False, default=0)
    created_at = Column(Text, server_default=func.datetime("now"))

    user = relationship("User", back_populates="tamo_messages")


class ScheduleMessage(Base):
    __tablename__ = "schedule_messages"

    chat_id = Column(
        BigInteger, ForeignKey("users.chat_id", ondelete="CASCADE"), primary_key=True
    )
    message_id = Column(Integer, nullable=False)
    updated_at = Column(Text, server_default=func.datetime("now"))

    user = relationship("User", back_populates="schedule_message")


class BotStats(Base):
    __tablename__ = "bot_stats"
    __table_args__ = (CheckConstraint("id = 1", name="single_row"),)

    id = Column(Integer, primary_key=True, default=1)
    messages_sent = Column(Integer, nullable=False, default=0)
    messages_read = Column(Integer, nullable=False, default=0)


class Dictionary(Base):
    __tablename__ = "dictionary"
    __table_args__ = (
        CheckConstraint(
            f"source_lang IN ({','.join(repr(k) for k in LANG_NAMES.keys())})",
            name="source_lang_check",
        ),
        CheckConstraint(
            f"target_lang IN ({','.join(repr(k) for k in LANG_NAMES.keys())})",
            name="target_lang_check",
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    chat_id = Column(
        BigInteger, ForeignKey("users.chat_id", ondelete="CASCADE"), nullable=True
    )
    source_lang = Column(Text, nullable=False)
    target_lang = Column(Text, nullable=False)
    source_entity = Column(Text, nullable=False)
    target_entity = Column(Text, nullable=False)
    created_at = Column(Text, server_default=func.datetime("now"))


# ── Init ───────────────────────────────────────────────────────────────────────


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Добавить колонку silent в существующие БД (SQLite)
        try:
            await conn.execute(text("ALTER TABLE users ADD COLUMN silent INTEGER NOT NULL DEFAULT 0"))
        except Exception:
            pass
        try:
            await conn.execute(text("ALTER TABLE users ADD COLUMN telegram_username TEXT"))
        except Exception:
            pass
        for col_sql in (
            "ALTER TABLE grades ADD COLUMN topic TEXT",
            "ALTER TABLE grades ADD COLUMN teacher TEXT",
        ):
            try:
                await conn.execute(text(col_sql))
            except Exception:
                pass

    # ensure the single BotStats row exists
    async with AsyncSession() as session:
        async with session.begin():
            existing = await session.get(BotStats, 1)
            if existing is None:
                session.add(BotStats(id=1, messages_sent=0, messages_read=0))
