"""Baseline logger — the no-AI comparison condition.

Plain form: search a food in the curated table, enter grams, save.
We record time-on-task and the number of corrections for the evaluation.
"""

import time
import uuid

import streamlit as st

import db
from nutrition import lookup

st.title("Add by hand")
st.caption("Search a food and enter the grams. No AI on this page: it is the comparison baseline.")

user = st.session_state["user_name"]

# --- session state ---------------------------------------------------------
if "baseline_cart" not in st.session_state:
    st.session_state.baseline_cart = []
if "baseline_corrections" not in st.session_state:
    st.session_state.baseline_corrections = 0
if "baseline_started" not in st.session_state:
    st.session_state.baseline_started = time.time()

# Show a message that survived the rerun after saving.
if "baseline_flash" in st.session_state:
    st.success(st.session_state.pop("baseline_flash"))

cart: list[dict] = st.session_state.baseline_cart


def _recalc(item: dict) -> None:
    item.update(lookup.scale(item["per100"], item["grams"]))


def _reset() -> None:
    st.session_state.baseline_cart = []
    st.session_state.baseline_corrections = 0
    st.session_state.baseline_started = time.time()


# --- food search -----------------------------------------------------------
def _add_to_meal(food: dict, grams: float) -> None:
    item = {
        "id": uuid.uuid4().hex[:8],
        "name": food["name"],
        "grams": float(grams),
        "per100": {k: food[k] for k in ("kcal", "protein", "carbs", "fat")},
    }
    _recalc(item)
    st.session_state.baseline_cart.append(item)
    st.session_state.baseline_search = ""  # ready for the next food


st.subheader("Add a food")
query = st.text_input(
    "Search",
    placeholder="Type a food, for example rice, and press Enter",
    icon=":material/search:",
    key="baseline_search",
)
matches = lookup.search_foods(query)

if query.strip() and not matches:
    st.info("No food found. Try a shorter word or another spelling.")

if matches:
    by_name = {f["name"]: f for f in matches}
    with st.container(height=280 if len(matches) > 6 else "content"):
        selected_name = st.radio(
            "Matching foods",
            list(by_name),
            format_func=lambda n: f"{n} · {by_name[n]['kcal']:.0f} kcal per 100 g",
            key=f"pick_{query}",
        )
    selected = by_name[selected_name]

    col_grams, col_add = st.columns(2, vertical_alignment="bottom")
    with col_grams:
        grams = st.number_input(
            "Grams",
            min_value=1.0,
            max_value=2000.0,
            value=float(selected["default_grams"]),
            step=10.0,
            format="%.0f",
            key=f"pick_grams_{selected_name}",
        )
    with col_add:
        st.button(
            "Add to meal",
            type="primary",
            width="stretch",
            on_click=_add_to_meal,
            args=(selected, grams),
        )

    preview = lookup.scale(selected, grams)
    st.caption(
        f"{selected_name}: {preview['kcal']:.0f} kcal · "
        f"P {preview['protein']:.1f} g · C {preview['carbs']:.1f} g · F {preview['fat']:.1f} g"
    )

# --- cart ------------------------------------------------------------------
st.divider()
st.subheader("This meal")

if not cart:
    st.info("Nothing added yet.")
else:
    for item in list(cart):
        c1, c2, c3, c4 = st.columns([3, 2, 1.3, 0.6], vertical_alignment="center")
        c1.write(f"**{item['name']}**")
        new_grams = c2.number_input(
            "grams",
            min_value=1.0,
            max_value=2000.0,
            value=float(item["grams"]),
            step=10.0,
            key=f"g_{item['id']}",
            format="%.0f",
            label_visibility="collapsed",
        )
        if abs(new_grams - item["grams"]) > 0.01:
            item["grams"] = float(new_grams)
            _recalc(item)
            st.session_state.baseline_corrections += 1
        c3.write(f"{item['kcal']:.0f} kcal")
        if c4.button("", icon=":material/close:", key=f"rm_{item['id']}", help="Remove item"):
            cart.remove(item)
            st.session_state.baseline_corrections += 1
            st.rerun()

    total_kcal = sum(i["kcal"] for i in cart)
    st.markdown(f"**Meal total: {total_kcal:.0f} kcal**")

# --- save ------------------------------------------------------------------
st.divider()
meal_name = st.text_input("Meal name", value="Meal")

actions = st.container(horizontal=True)
with actions:
    if st.button("Save meal", type="primary", disabled=not cart):
        items = [
            {
                "name": i["name"],
                "grams": i["grams"],
                "kcal": i["kcal"],
                "protein": i["protein"],
                "carbs": i["carbs"],
                "fat": i["fat"],
                "confidence": "high",
                "source": "manual",
            }
            for i in cart
        ]
        db.add_meal(user, meal_name or "Meal", "manual", items)
        duration = time.time() - st.session_state.baseline_started
        corrections = st.session_state.baseline_corrections
        db.log_event(
            user,
            "log_meal",
            "manual",
            duration_s=round(duration, 1),
            corrections=corrections,
            detail=f"{len(items)} item(s)",
        )
        st.session_state.baseline_flash = (
            f"Saved {len(items)} item(s), {sum(i['kcal'] for i in items):.0f} kcal — "
            f"{duration:.0f}s, {corrections} correction(s)."
        )
        _reset()
        st.rerun()

with actions:
    if st.button("Start over"):
        _reset()
        st.rerun()

# --- today's total ---------------------------------------------------------
totals = db.day_totals(user)
st.caption(f"Today so far: {totals['kcal']:.0f} kcal across {totals['meals']} meal(s).")
