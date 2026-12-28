"""Central configuration. Never hardcode keys.

Settings come from Streamlit's Secrets (online) or from .env (on your computer).
"""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def setting(name: str, default: str = "") -> str:
    """Read a setting now, so a changed secret works without a restart."""
    try:
        import streamlit as st

        if name in st.secrets:
            return str(st.secrets[name]).strip()
    except Exception:  # noqa: BLE001 - no secrets file is normal when running locally
        pass
    return os.getenv(name, "").strip() or default


# --- ChatAI platform (OpenAI-compatible) -----------------------------------
def chatai_base_url() -> str:
    return setting("CHATAI_BASE_URL", "https://chat-ai.academiccloud.de/v1").rstrip("/")


def chatai_api_key() -> str:
    return setting("CHATAI_API_KEY")


def text_model() -> str:
    return setting("TEXT_MODEL", "deepseek-v4.1-flash-1017")


def vision_model() -> str:
    return setting("VISION_MODEL") or text_model()


# --- App -------------------------------------------------------------------
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "app.db"

DEFAULT_GOAL_KCAL = int(setting("DEFAULT_GOAL_KCAL", "2000"))
