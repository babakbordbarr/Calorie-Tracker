"""Talk to the ChatAI model.

The model only understands the message: which foods, how many grams, and what the
user wants. It never supplies calories. Those come from `nutrition/`.
"""

from __future__ import annotations

import base64
import io
import json
import re
from typing import Any

import openai
from PIL import Image, ImageOps

import config
from nutrition import lookup

INTENTS = {"log", "info", "chat"}
HISTORY_TURNS = 12
MAX_ITEMS = 20

SYSTEM_PROMPT = """You are CalorAI, the friendly assistant inside a calorie tracker app.
Answer in the language of the user's latest message, in one to three short sentences.

Reply with ONE JSON object and nothing else:
{"intent": "log" | "info" | "chat", "reply": "text for the user", "meal_name": "short name", "items": [{"food": "name", "grams": 120}]}

intent:
- "log": the user ate or drank something, sent a photo of food, or is changing the open meal.
  List the COMPLETE meal in items, including the unchanged foods of the open meal.
- "info": the user asks about the calories or nutrients of a food. List that food in items.
- "chat": anything else, such as advice, a summary of the day or a question back to the user. items is [].

Foods:
- "food" must be copied exactly from the FOOD LIST, whatever language the user writes in.
- If nothing on the list is really the same food, split the dish into parts that are on the list,
  or write a simple English name yourself. Never swap in a different food.
- "grams" is the amount in grams (for drinks, millilitres). Estimate a normal portion if the user
  gave none, and say in the reply which portion you assumed.
- Never add foods the user did not mention or that are not visible in the photo.
- If the message is too vague to guess, use "chat" and ask ONE short question with two or three options.

Numbers:
- Never state calories, protein, carbs or fat of a food in the reply. The app looks them up in its
  database and shows them below your reply.
- For questions about the day, use only the numbers under TODAY.
- The meal is not saved until the user presses "Save meal". Never say that it is saved.

You are not a doctor or dietitian. Do not judge what people eat. For very low calorie goals, signs of an
eating disorder or a medical condition, kindly suggest talking to a professional.
"""


class ChatError(Exception):
    """A problem with a message that can be shown to the user."""


def is_connected() -> bool:
    return bool(config.chatai_api_key())


# --- choosing the model ----------------------------------------------------
_model_ids: dict[tuple[str, str], list[str]] = {}


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z]+|\d+(?:\.\d+)?", text.lower()))


def match_model(wanted: str, available: list[str]) -> str:
    """Find the platform's id for a model name, such as "DeepSeek V4.1 Flash 1017"."""
    if wanted in available:
        return wanted
    matches = [m for m in available if _tokens(wanted) <= _tokens(m)]
    return min(matches, key=len) if matches else wanted


def _resolve_model(client: openai.OpenAI, wanted: str) -> str:
    key = (config.chatai_base_url(), config.chatai_api_key())
    if key not in _model_ids:
        try:
            _model_ids[key] = [m.id for m in client.models.list().data]
        except openai.OpenAIError:
            return wanted
    return match_model(wanted, _model_ids[key])


# --- building the request --------------------------------------------------
def image_to_data_url(data: bytes, max_side: int = 1024) -> str:
    """Shrink a photo and drop its metadata (such as the location) before sending it."""
    try:
        with Image.open(io.BytesIO(data)) as original:
            photo = ImageOps.exif_transpose(original).convert("RGB")
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ChatError("I couldn't open that photo. Please try a JPG or PNG.") from exc
    photo.thumbnail((max_side, max_side))
    out = io.BytesIO()
    photo.save(out, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()


def _context(totals: dict[str, float], goal: int, draft: dict[str, Any] | None) -> str:
    lines = [
        "TODAY (saved meals only)",
        f"eaten {totals['kcal']:.0f} kcal of a {goal} kcal goal, {goal - totals['kcal']:.0f} kcal left; "
        f"protein {totals['protein']:.0f} g, carbs {totals['carbs']:.0f} g, fat {totals['fat']:.0f} g",
        "",
        "OPEN MEAL (not saved yet)",
    ]
    if draft:
        lines += [f"- {i['name']}: {i['grams']:.0f} g" for i in draft["items"]]
    else:
        lines.append("none")
    return "\n".join(lines)


def _build_messages(
    history: list[dict[str, str]],
    text: str,
    image_url: str | None,
    context: str,
) -> list[dict[str, Any]]:
    system = f"{SYSTEM_PROMPT}\nFOOD LIST\n" + "\n".join(lookup.all_food_names())
    body = f"{context}\n\nUSER MESSAGE\n{text or 'Here is a photo of my meal.'}"
    content: Any = body
    if image_url:
        content = [
            {"type": "text", "text": body},
            {"type": "image_url", "image_url": {"url": image_url}},
        ]
    return [
        {"role": "system", "content": system},
        *history[-HISTORY_TURNS:],
        {"role": "user", "content": content},
    ]


# --- reading the answer ----------------------------------------------------
def parse_answer(raw: str) -> dict[str, Any]:
    """Turn the model's text into a checked answer. Never raises on odd output."""
    text = re.sub(r"<think>.*?</think>", "", raw or "", flags=re.DOTALL).strip()
    data: Any = None
    decoder = json.JSONDecoder()
    for start in (m.start() for m in re.finditer(r"\{", text)):
        try:
            candidate, _ = decoder.raw_decode(text[start:])
        except ValueError:
            continue
        if isinstance(candidate, dict) and ("reply" in candidate or "intent" in candidate):
            data = candidate
            break
    if data is None:
        if not text or "{" in text:
            raise ChatError("I got an answer I couldn't read. Please send your message again.")
        return {"intent": "chat", "reply": text, "meal_name": "", "items": []}

    raw_items = data.get("items")
    items = []
    for item in raw_items if isinstance(raw_items, list) else []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("food") or "").strip()
        try:
            grams = float(item.get("grams"))
        except (TypeError, ValueError):
            continue
        if name and 0 < grams < float("inf"):
            items.append({"food": name[:100], "grams": min(max(grams, 1.0), 2000.0)})

    intent = data.get("intent") if data.get("intent") in INTENTS else "chat"
    if not items:
        intent = "chat"
    return {
        "intent": intent,
        "reply": str(data.get("reply") or "").strip(),
        "meal_name": str(data.get("meal_name") or "").strip()[:60],
        "items": items[:MAX_ITEMS],
    }


def ask(
    history: list[dict[str, str]],
    text: str,
    totals: dict[str, float],
    goal: int,
    draft: dict[str, Any] | None = None,
    image: bytes | None = None,
) -> dict[str, Any]:
    """Send one message and return {intent, reply, meal_name, items}."""
    image_url = image_to_data_url(image) if image else None
    client = openai.OpenAI(
        base_url=config.chatai_base_url(),
        api_key=config.chatai_api_key(),
        timeout=90,
        max_retries=1,
    )
    model = _resolve_model(client, config.vision_model() if image else config.text_model())
    try:
        response = client.chat.completions.create(
            model=model,
            messages=_build_messages(history, text, image_url, _context(totals, goal, draft)),
            temperature=0.2,
            max_tokens=4000,
        )
    except (openai.AuthenticationError, openai.PermissionDeniedError) as exc:
        raise ChatError("ChatAI didn't accept the API key. Please check it in the app's Secrets.") from exc
    except openai.RateLimitError as exc:
        raise ChatError("ChatAI's request limit is reached. Please try again in a little while.") from exc
    except openai.NotFoundError as exc:
        raise ChatError(f"ChatAI doesn't know the model “{model}”. Please check TEXT_MODEL in the Secrets.") from exc
    except openai.APIConnectionError as exc:
        raise ChatError("I can't reach ChatAI right now. Please try again in a moment.") from exc
    except openai.APIStatusError as exc:
        raise ChatError(f"ChatAI reported a problem (error {exc.status_code}). Please try again.") from exc
    if not response.choices:
        raise ChatError("ChatAI sent an empty answer. Please try again.")
    return parse_answer(response.choices[0].message.content or "")


# --- calories, from the database only --------------------------------------
def add_nutrition(items: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    """Look up each food. Returns the found items and the names that were not found."""
    found, missing = [], []
    for item in items:
        food = lookup.find_food(item["food"], strict=True)
        if food is None:
            missing.append(item["food"])
            continue
        found.append(
            {
                "name": food["matched_name"],
                "grams": item["grams"],
                "per100": food["per100"],
                "confidence": food["confidence"],
                "source": food["source"],
                **lookup.scale(food["per100"], item["grams"]),
            }
        )
    return found, missing
