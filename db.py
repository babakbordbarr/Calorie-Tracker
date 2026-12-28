"""SQLite storage: meals, meal items, goals and evaluation events.

One connection per call keeps things simple and thread-safe enough for a
prototype (Streamlit reruns the script on every interaction).
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import date, datetime
from typing import Any

from config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS meals (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_name    TEXT NOT NULL,
    eaten_on     TEXT NOT NULL,          -- YYYY-MM-DD
    eaten_at     TEXT NOT NULL,          -- ISO timestamp
    meal_name    TEXT NOT NULL,
    input_type   TEXT NOT NULL,          -- photo | text | photo+text | manual
    notes        TEXT DEFAULT '',
    client_token TEXT,                   -- idempotency key: one save per turn
    created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS meal_items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    meal_id     INTEGER NOT NULL REFERENCES meals(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    grams       REAL NOT NULL,
    kcal        REAL NOT NULL,
    protein     REAL NOT NULL,
    carbs       REAL NOT NULL,
    fat         REAL NOT NULL,
    confidence  TEXT DEFAULT '',
    source      TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS goals (
    user_name   TEXT PRIMARY KEY,
    kcal_goal   INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_name   TEXT,
    event_type  TEXT NOT NULL,          -- log_meal | edit | delete | summary
    input_type  TEXT,
    duration_s  REAL,
    corrections INTEGER DEFAULT 0,
    detail      TEXT DEFAULT '',
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_meals_user_day ON meals(user_name, eaten_on);
CREATE INDEX IF NOT EXISTS idx_items_meal ON meal_items(meal_id);
"""


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def init_db() -> None:
    with closing(_connect()) as conn:
        conn.executescript(SCHEMA)
        # Migration for databases created before client_token existed.
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(meals)")}
        if "client_token" not in columns:
            conn.execute("ALTER TABLE meals ADD COLUMN client_token TEXT")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_meals_token "
            "ON meals(client_token) WHERE client_token IS NOT NULL"
        )
        conn.commit()


# --- meals -----------------------------------------------------------------
def _insert_items(conn: sqlite3.Connection, meal_id: int, items: list[dict[str, Any]]) -> None:
    conn.executemany(
        """INSERT INTO meal_items
           (meal_id, name, grams, kcal, protein, carbs, fat, confidence, source)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            (
                meal_id,
                it["name"],
                float(it["grams"]),
                float(it["kcal"]),
                float(it["protein"]),
                float(it["carbs"]),
                float(it["fat"]),
                it.get("confidence", ""),
                it.get("source", ""),
            )
            for it in items
        ],
    )


def add_meal(
    user_name: str,
    meal_name: str,
    input_type: str,
    items: list[dict[str, Any]],
    eaten_on: str | None = None,
    notes: str = "",
    client_token: str | None = None,
) -> int:
    """Insert a meal with its items. Returns the new (or existing) meal id.

    If `client_token` was already used, the existing meal id is returned and
    nothing is inserted — this is what stops a rerun from saving twice.
    """
    day = eaten_on or date.today().isoformat()
    with closing(_connect()) as conn:
        if client_token:
            existing = conn.execute(
                "SELECT id FROM meals WHERE client_token = ?", (client_token,)
            ).fetchone()
            if existing:
                return int(existing["id"])

        try:
            cur = conn.execute(
                """INSERT INTO meals
                   (user_name, eaten_on, eaten_at, meal_name, input_type, notes,
                    client_token, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (user_name, day, _now(), meal_name, input_type, notes, client_token, _now()),
            )
        except sqlite3.IntegrityError:
            row = conn.execute(
                "SELECT id FROM meals WHERE client_token = ?", (client_token,)
            ).fetchone()
            return int(row["id"]) if row else -1

        meal_id = int(cur.lastrowid)
        _insert_items(conn, meal_id, items)
        conn.commit()
    return meal_id


def get_meal(meal_id: int) -> dict[str, Any] | None:
    with closing(_connect()) as conn:
        meal = conn.execute("SELECT * FROM meals WHERE id = ?", (meal_id,)).fetchone()
        if not meal:
            return None
        items = conn.execute(
            "SELECT * FROM meal_items WHERE meal_id = ? ORDER BY id", (meal_id,)
        ).fetchall()
    entry = dict(meal)
    entry["items"] = [dict(i) for i in items]
    return entry


def list_meals(user_name: str, day: str | None = None) -> list[dict[str, Any]]:
    day = day or date.today().isoformat()
    with closing(_connect()) as conn:
        meals = conn.execute(
            "SELECT * FROM meals WHERE user_name = ? AND eaten_on = ? ORDER BY eaten_at",
            (user_name, day),
        ).fetchall()
        result = []
        for meal in meals:
            items = conn.execute(
                "SELECT * FROM meal_items WHERE meal_id = ? ORDER BY id", (meal["id"],)
            ).fetchall()
            entry = dict(meal)
            entry["items"] = [dict(i) for i in items]
            result.append(entry)
    return result


def day_totals(user_name: str, day: str | None = None) -> dict[str, float]:
    day = day or date.today().isoformat()
    with closing(_connect()) as conn:
        row = conn.execute(
            """SELECT COALESCE(SUM(i.kcal), 0)    AS kcal,
                      COALESCE(SUM(i.protein), 0) AS protein,
                      COALESCE(SUM(i.carbs), 0)   AS carbs,
                      COALESCE(SUM(i.fat), 0)     AS fat,
                      COUNT(DISTINCT m.id)        AS meals
               FROM meals m
               JOIN meal_items i ON i.meal_id = m.id
               WHERE m.user_name = ? AND m.eaten_on = ?""",
            (user_name, day),
        ).fetchone()
    return dict(row)


def replace_items(meal_id: int, items: list[dict[str, Any]]) -> None:
    """Swap the foods of a saved meal, for a correction made in the chat."""
    with closing(_connect()) as conn:
        conn.execute("DELETE FROM meal_items WHERE meal_id = ?", (meal_id,))
        _insert_items(conn, meal_id, items)
        conn.commit()


def delete_meal(meal_id: int) -> None:
    with closing(_connect()) as conn:
        conn.execute("DELETE FROM meals WHERE id = ?", (meal_id,))
        conn.commit()


def update_item(item_id: int, **fields: Any) -> None:
    allowed = {"name", "grams", "kcal", "protein", "carbs", "fat", "confidence", "source"}
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return
    assignments = ", ".join(f"{k} = ?" for k in updates)
    with closing(_connect()) as conn:
        conn.execute(
            f"UPDATE meal_items SET {assignments} WHERE id = ?",
            (*updates.values(), item_id),
        )
        conn.commit()


# --- goals -----------------------------------------------------------------
def set_goal(user_name: str, kcal_goal: int) -> None:
    with closing(_connect()) as conn:
        conn.execute(
            """INSERT INTO goals (user_name, kcal_goal) VALUES (?, ?)
               ON CONFLICT(user_name) DO UPDATE SET kcal_goal = excluded.kcal_goal""",
            (user_name, int(kcal_goal)),
        )
        conn.commit()


def get_goal(user_name: str) -> int | None:
    with closing(_connect()) as conn:
        row = conn.execute(
            "SELECT kcal_goal FROM goals WHERE user_name = ?", (user_name,)
        ).fetchone()
    return int(row["kcal_goal"]) if row else None


# --- users & events --------------------------------------------------------
def list_users() -> list[str]:
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT DISTINCT user_name FROM meals ORDER BY user_name"
        ).fetchall()
    return [r["user_name"] for r in rows]


def log_event(
    user_name: str,
    event_type: str,
    input_type: str | None = None,
    duration_s: float | None = None,
    corrections: int = 0,
    detail: str = "",
) -> None:
    with closing(_connect()) as conn:
        conn.execute(
            """INSERT INTO events
               (user_name, event_type, input_type, duration_s, corrections, detail, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (user_name, event_type, input_type, duration_s, corrections, detail, _now()),
        )
        conn.commit()


def list_events(limit: int = 500) -> list[dict[str, Any]]:
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]
