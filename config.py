import os
from dotenv import load_dotenv
from cryptography.fernet import Fernet

load_dotenv()

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")
FERNET_KEY: str = os.getenv("FERNET_KEY", "")
CHECK_INTERVAL_MINUTES: int = int(os.getenv("CHECK_INTERVAL_MINUTES", "5"))
DB_PATH: str = os.getenv("DB_PATH", "data/tamo_bot.db")
DEEPL_API_KEY: str = os.getenv("DEEPL_API_KEY", "")
DEEPL_OPTIONS: dict = {"formality": "prefer_more", "tag_handling": "html"}
MASTER_USER: str = os.getenv("MASTER_USER", "")
BUSINESS_CONNECTION_ID: str = os.getenv("BUSINESS_CONNECTION_ID", "")  # для send_checklist (опционально)
SQLALCHEMY_URL: str = os.getenv("SQLALCHEMY_URL", f"sqlite+aiosqlite:///{DB_PATH}")
TAMO_CONTENT_LANG = "lt"

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN is not set in .env")
if not FERNET_KEY:
    raise ValueError("FERNET_KEY is not set in .env")

fernet = Fernet(FERNET_KEY.encode())


def encrypt(text: str) -> str:
    return fernet.encrypt(text.encode()).decode()


def decrypt(token: str) -> str:
    return fernet.decrypt(token.encode()).decode()
