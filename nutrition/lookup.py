"""Turn a food name + grams into calories and macros.

Order of lookup:
  1. curated fallback table (fast, offline, good for generic foods)
  2. Open Food Facts (branded / packaged products, needs internet)

The LLM never provides calories — only names and grams. This module is the
single place where numbers come from.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

import requests

FALLBACK_CSV = Path(__file__).with_name("fallback_table.csv")

OFF_SEARCH_URL = "https://world.openfoodfacts.org/cgi/search.pl"
OFF_HEADERS = {"User-Agent": "CalorieTrackerPrototype/0.1 (university AI-literacy project)"}


# --- text normalisation ----------------------------------------------------
def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = text.lower()
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _similarity(query: str, candidate: str) -> int:
    """Rough 0-100 similarity between two food names."""
    q, c = _norm(query), _norm(candidate)
    if not q or not c:
        return 0
    if q == c:
        return 100
    if q in c or c in q:
        return max(50, 85 - abs(len(c) - len(q)))
    q_tokens, c_tokens = set(q.split()), set(c.split())
    overlap = len(q_tokens & c_tokens)
    if not overlap:
        return 0
    return int(60 * overlap / max(len(q_tokens), 1))


# --- fallback table --------------------------------------------------------
@lru_cache(maxsize=1)
def load_fallback() -> list[dict[str, Any]]:
    foods: list[dict[str, Any]] = []
    with FALLBACK_CSV.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            aliases = [a.strip() for a in row["aliases"].split("|") if a.strip()]
            foods.append(
                {
                    "name": row["name"],
                    "aliases": aliases,
                    "kcal": float(row["kcal_per_100g"]),
                    "protein": float(row["protein_per_100g"]),
                    "carbs": float(row["carbs_per_100g"]),
                    "fat": float(row["fat_per_100g"]),
                    "default_grams": float(row["default_grams"]),
                }
            )
    return foods


def all_food_names() -> list[str]:
    return [f["name"] for f in load_fallback()]


def search_fallback(query: str, limit: int = 5) -> list[tuple[int, dict[str, Any]]]:
    scored: list[tuple[int, dict[str, Any]]] = []
    for food in load_fallback():
        best = max(
            (_similarity(query, cand) for cand in [food["name"], *food["aliases"]]),
            default=0,
        )
        if best > 0:
            scored.append((best, food))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return scored[:limit]


def lookup_fallback(query: str, min_score: int = 45) -> tuple[dict[str, Any] | None, int]:
    matches = search_fallback(query, limit=1)
    if matches and matches[0][0] >= min_score:
        return matches[0][1], matches[0][0]
    return None, 0


# --- Open Food Facts -------------------------------------------------------
def lookup_off(query: str, timeout: float = 8.0) -> dict[str, Any] | None:
    params = {
        "search_terms": query,
        "search_simple": 1,
        "action": "process",
        "json": 1,
        "page_size": 10,
        "fields": "product_name,brands,nutriments",
    }
    try:
        resp = requests.get(OFF_SEARCH_URL, params=params, headers=OFF_HEADERS, timeout=timeout)
        resp.raise_for_status()
        products = resp.json().get("products", [])
    except Exception:  # noqa: BLE001 - network/JSON issues should not crash the app
        return None

    best: dict[str, Any] | None = None
    best_score = 0
    for product in products:
        nutriments = product.get("nutriments") or {}
        kcal = nutriments.get("energy-kcal_100g")
        if kcal is None and nutriments.get("energy_100g") is not None:
            try:
                kcal = float(nutriments["energy_100g"]) / 4.184  # kJ -> kcal
            except (TypeError, ValueError):
                kcal = None
        try:
            kcal = float(kcal)
        except (TypeError, ValueError):
            continue
        if not 0 <= kcal <= 900:
            continue

        name = (product.get("product_name") or "").strip()
        if not name:
            continue

        score = _similarity(query, f"{name} {product.get('brands', '')}")
        if score > best_score:
            best_score = score
            best = {
                "name": name,
                "brands": product.get("brands", ""),
                "kcal": kcal,
                "protein": float(nutriments.get("proteins_100g") or 0),
                "carbs": float(nutriments.get("carbohydrates_100g") or 0),
                "fat": float(nutriments.get("fat_100g") or 0),
            }
    return best if best_score >= 30 else None


# --- public API ------------------------------------------------------------
def find_food(name: str, use_off: bool = True, strict: bool = False) -> dict[str, Any] | None:
    """Return the values per 100 g for a food name, or None if not found.

    `strict` accepts only an exact name or alias from the table. The chat uses it,
    because a loose match can pick a wrong food ("protein shake" finds a fish).
    """
    query = _norm(name)
    food = next((f for f in load_fallback() if _norm(f["name"]) == query), None)
    score = 100
    if food is None:
        food, score = lookup_fallback(name, min_score=100 if strict else 45)
    source = "fallback"

    if food is None and use_off:
        food = lookup_off(name)
        source = "openfoodfacts"

    if food is None:
        return None
    return {
        "matched_name": food["name"],
        "per100": {k: food[k] for k in ("kcal", "protein", "carbs", "fat")},
        "confidence": "high" if source == "fallback" and score >= 80 else "medium",
        "source": source,
    }


def scale(per100: dict[str, float], grams: float) -> dict[str, float]:
    """Turn values per 100 g into values for `grams`."""
    factor = float(grams) / 100.0
    return {
        "kcal": round(per100["kcal"] * factor / 5) * 5,  # nearest 5 kcal
        "protein": round(per100["protein"] * factor, 1),
        "carbs": round(per100["carbs"] * factor, 1),
        "fat": round(per100["fat"] * factor, 1),
    }


def lookup_item(name: str, grams: float, use_off: bool = True) -> dict[str, Any] | None:
    """Return a nutrition dict for `grams` of `name`, or None if not found."""
    found = find_food(name, use_off)
    if found is None:
        return None
    return {
        "name": name,
        "matched_name": found["matched_name"],
        "grams": float(grams),
        **scale(found["per100"], grams),
        "confidence": found["confidence"],
        "source": found["source"],
    }
