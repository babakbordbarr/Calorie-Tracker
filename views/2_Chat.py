"""AI chat — describe or photograph a meal, check the portions, save it.

The model names the foods and grams. The calories come from the food database.
"""

import json
import time
import uuid

import streamlit as st

import config
import db
import ui
from llm import chat
from nutrition import lookup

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
    st.session_state.chat_draft = None  # the meal that is not saved yet
messages: list[dict] = st.session_state.chat_messages


def add_message(role: str, text: str, **extra) -> None:
    messages.append({"role": role, "text": text, **extra})


def show_message(message: dict) -> None:
    avatar = ":material/person:" if message["role"] == "user" else ":material/nutrition:"
    with st.chat_message(message["role"], avatar=avatar):
        if message.get("image"):
            st.image(message["image"], width=240)
        if message["text"]:
            st.markdown(message["text"])
        if message.get("items"):
            ui.food_table(message["items"])


def send(text: str, image: bytes | None) -> None:
    """Ask the model and put its answer, with looked-up calories, into the chat."""
    draft = st.session_state.chat_draft
    try:
        answer = chat.ask(
            st.session_state.chat_history, text, db.day_totals(user), goal, draft=draft, image=image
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

    if answer["intent"] == "log" and found:
        kind = "photo+text" if image and text else "photo" if image else "text"
        st.session_state.chat_draft = {
            "id": uuid.uuid4().hex[:8],
            "meal_name": answer["meal_name"] or "Meal",
            "items": [{**item, "id": uuid.uuid4().hex[:8]} for item in found],
            "input_type": draft["input_type"] if draft else kind,
            "started": draft["started"] if draft else st.session_state.chat_asked_at,
            "corrections": draft["corrections"] + 1 if draft else 0,
        }
        found = []
    add_message("assistant", reply or "Here is what I found.", items=found)


def show_draft(draft: dict) -> None:
    """The open meal: change portions, remove foods, then save or discard."""
    with st.container(border=True, key="draft"):
        draft["meal_name"] = st.text_input(
            "Meal name", value=draft["meal_name"], key=f"name_{draft['id']}", max_chars=60
        )
        for item in list(draft["items"]):
            food, controls = st.columns([3, 2.6], vertical_alignment="center")
            row = controls.container(horizontal=True, vertical_alignment="center")
            grams = row.number_input(
                f"Grams of {item['name']}",
                min_value=1.0,
                max_value=2000.0,
                value=float(item["grams"]),
                step=10.0,
                format="%.0f",
                key=f"grams_{item['id']}",
                label_visibility="collapsed",
            )
            if abs(grams - item["grams"]) > 0.01:
                item["grams"] = float(grams)
                item.update(lookup.scale(item["per100"], grams))
                draft["corrections"] += 1
            with food:
                ui.food_table([item])
            if row.button("", icon=":material/close:", key=f"rm_{item['id']}", help=f"Remove {item['name']}"):
                draft["items"].remove(item)
                draft["corrections"] += 1
                if not draft["items"]:
                    st.session_state.chat_draft = None
                st.rerun()

        total = sum(i["kcal"] for i in draft["items"])
        with st.container(horizontal=True, vertical_alignment="center"):
            if st.button(f"Save meal · {total:,.0f} kcal", type="primary", key="save_draft"):
                save_draft(draft, total)
                st.rerun()
            if st.button("Discard", key="discard_draft"):
                st.session_state.chat_draft = None
                st.rerun()


def save_draft(draft: dict, total: float) -> None:
    meal_name = draft["meal_name"].strip() or "Meal"
    db.add_meal(user, meal_name, draft["input_type"], draft["items"])
    db.log_event(
        user,
        "log_meal",
        draft["input_type"],
        duration_s=round(time.time() - draft["started"], 1),
        corrections=draft["corrections"],
        detail=f"{len(draft['items'])} item(s)",
    )
    st.session_state.chat_draft = None
    left = goal - db.day_totals(user)["kcal"]
    rest = (
        f"You have {left:,.0f} kcal left today."
        if left >= 0
        else f"You are {-left:,.0f} kcal over your goal today."
    )
    add_message("assistant", f"Saved, {total:,.0f} kcal. {rest}")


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
    "Write it in your own words or add a photo. The AI recognises the food, and the calories come "
    "from the food database. Messages and photos are sent to ChatAI."
)

prompt = st.chat_input(
    "Write what you ate, or ask something",
    accept_file=True,
    file_type=["jpg", "jpeg", "png", "webp"],
    max_chars=1000,
)
text = (prompt.text or "").strip() if prompt else ""
image = prompt.files[0].getvalue() if prompt and prompt.files else None

for message in messages:
    show_message(message)

if not messages and not prompt:
    chosen = st.pills("Try one of these", EXAMPLES, key="chat_example")
    text = chosen or ""

if text or image:
    st.session_state.chat_asked_at = time.time()
    add_message("user", text, image=image)
    show_message(messages[-1])
    with st.spinner("Thinking…"):
        send(text, image)
    st.rerun()

if st.session_state.chat_draft:
    show_draft(st.session_state.chat_draft)
