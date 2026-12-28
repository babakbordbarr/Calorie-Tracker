"""AI chat — describe or photograph a meal, and the app saves it right away.

The model names the foods and grams. The calories come from the food database.
Under each saved meal, the grams can be corrected or the meal undone.
"""

import json
import time
import uuid

import streamlit as st

import config
import db
import ui
from llm import chat

user = st.session_state["user_name"]
goal = db.get_goal(user) or config.DEFAULT_GOAL_KCAL

EXAMPLES = [
    "Two eggs and a slice of bread",
    "How many calories are in a banana?",
    "What fits into the rest of my day?",
]

# --- session state: a new name starts a new chat -----------------------------
if st.session_state.get("chat_user") != user:
    st.session_state.chat_user = user
    st.session_state.chat_messages = []  # shown on screen
    st.session_state.chat_history = []  # sent to the model
messages: list[dict] = st.session_state.chat_messages


def add_message(role: str, text: str, **extra) -> None:
    messages.append({"role": role, "text": text, **extra})


def last_saved() -> dict | None:
    """The newest meal from this chat that still exists."""
    for message in reversed(messages):
        meal = db.get_meal(message["meal_id"]) if message.get("meal_id") else None
        if meal:
            return meal
    return None


def show_message(message: dict, newest_meal_id: int | None = None) -> None:
    avatar = ":material/person:" if message["role"] == "user" else ":material/nutrition:"
    with st.chat_message(message["role"], avatar=avatar):
        if message.get("image"):
            st.image(message["image"], width=240)
        if message["text"]:
            st.markdown(message["text"])
        if message.get("items"):
            ui.food_table(message["items"])
        if message.get("meal_id"):
            show_meal(message["meal_id"], newest_meal_id)


def show_meal(meal_id: int, newest_meal_id: int | None) -> None:
    meal = db.get_meal(meal_id)
    if meal is None:
        st.caption("Undone. This meal is no longer counted.")
        return
    total = sum(item["kcal"] for item in meal["items"])
    with st.container(border=True):
        st.markdown(f"**Saved: {meal['meal_name']} · {total:,.0f} kcal**")
        if meal["input_type"].startswith("photo"):
            st.caption("Grams from a photo are an estimate. Correct them here if needed.")
        ui.meal_editor(meal, "Undo", ":material/undo:")
        if meal_id == newest_meal_id:
            left = goal - db.day_totals(user)["kcal"]
            st.caption(
                f"{left:,.0f} kcal left today" if left >= 0 else f"{-left:,.0f} kcal over your goal today"
            )


def send(text: str, image: bytes | None) -> None:
    """Ask the model, look up the calories and save the meal if there is one."""
    turn_id = uuid.uuid4().hex
    started = time.time()
    last_meal = last_saved()
    try:
        answer = chat.ask(
            st.session_state.chat_history, text, db.list_meals(user), goal, last_meal=last_meal, image=image
        )
    except chat.ChatError as exc:
        add_message("assistant", str(exc))
        return

    st.session_state.chat_history += [
        {"role": "user", "content": text or "(photo of a meal)"},
        {"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)},
    ]
    found, missing = chat.add_nutrition(answer["items"])
    reply = answer["reply"]
    if missing:
        reply += f"\n\nI have no calorie data for: {', '.join(missing)}. It isn't counted."

    if answer["action"] not in {"log", "update"} or not found:
        add_message("assistant", reply or "Here is what I found.", items=found)
        return

    if answer["action"] == "update" and last_meal:
        meal_id = last_meal["id"]
        db.replace_items(meal_id, found)
        db.log_event(user, "edit", last_meal["input_type"], corrections=1, detail="by message")
        for message in messages:  # the corrected meal moves down to the new answer
            if message.get("meal_id") == meal_id:
                message["meal_id"] = None
    else:
        kind = "photo+text" if image and text else "photo" if image else "text"
        # The token makes sure that one message can't save its meal twice.
        meal_id = db.add_meal(user, answer["meal_name"] or "Meal", kind, found, client_token=turn_id)
        db.log_event(
            user, "log_meal", kind, duration_s=round(time.time() - started, 1), detail=f"{len(found)} item(s)"
        )
    add_message("assistant", reply, meal_id=meal_id)


# --- page --------------------------------------------------------------------
st.title("What did you eat?")

if not chat.is_connected():
    st.caption("Describe your meal, and the app finds the calories.")
    with st.container(border=True):
        ui.empty_state(
            "The AI isn't connected yet",
            "Add CHATAI_API_KEY to the app's Secrets. Until then, you can add meals by hand.",
        )
        with st.container(horizontal=True, horizontal_alignment="center"):
            if st.button("Add by hand", type="primary", icon=":material/edit_note:"):
                st.switch_page("views/3_Baseline.py")
    st.stop()

st.caption(
    "Write it in your own words or add a photo. The meal is saved right away, with calories from the "
    "food database. Messages and photos are sent to ChatAI."
)

prompt = st.chat_input(
    "Write what you ate, or ask something",
    accept_file=True,
    file_type=["jpg", "jpeg", "png", "webp"],
    max_chars=1000,
)
text = (prompt.text or "").strip() if prompt else ""
image = prompt.files[0].getvalue() if prompt and prompt.files else None

newest_meal = last_saved()
for message in messages:
    show_message(message, newest_meal["id"] if newest_meal else None)

if not messages and not prompt:
    chosen = st.pills("Try one of these", EXAMPLES, key="chat_example")
    text = chosen or ""

if text or image:
    add_message("user", text, image=image)
    show_message(messages[-1])
    with st.spinner("Thinking…"):
        send(text, image)
    st.rerun()
