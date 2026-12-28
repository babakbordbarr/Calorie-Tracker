"""Central configuration. Reads secrets from .env — never hardcode keys."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# --- ChatAI platform (OpenAI-compatible) -----------------------------------
CHATAI_BASE_URL = os.getenv("CHATAI_BASE_URL", "").rstrip("/")
CHATAI_API_KEY = os.getenv("CHATAI_API_KEY", "")
TEXT_MODEL = os.getenv("TEXT_MODEL", "qwen3-30b-a3b-instruct")
VISION_MODEL = os.getenv("VISION_MODEL", "")

# --- App -------------------------------------------------------------------
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "app.db"

DEFAULT_GOAL_KCAL = int(os.getenv("DEFAULT_GOAL_KCAL", "2000"))
