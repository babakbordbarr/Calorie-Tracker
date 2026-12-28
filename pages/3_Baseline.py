"""Baseline logger — the no-AI comparison condition.

Plain form: pick a food from the curated table, enter grams, save.
We record time-on-task and the number of corrections for the evaluation.
"""

import time
import uuid

import streamlit as st

import db
from nutrition import lookup

st.set_page_config(page_title="Baseline logger", page_icon="📝")
st.title("📝 Baseline logger (no AI)")
st.caption("Plain form: pick a food, enter grams. This is the comparison baseline.")

user = st.session_state.get("user_name")
if not user:
    st.warning("Set your name on the Home page first.")
    st.stop()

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
    factor = item["grams"] / 100.0
    item["kcal"] = round(item["per100"]["kcal"] * factor / 5) * 5
    item["protein"] = round(item["per100"]["protein"] * factor, 1)
    item["carbs"] = round(item["per100"]["carbs"] * factor, 1)
    item["fat"] = round(item["per100"]["fat"] * factor, 1)


def _reset() -> None:
    st.session_state.baseline_cart = []
    st.session_state.baseline_corrections = 0
    st.session_state.baseline_started = time.time()


# --- food picker -----------------------------------------------------------
foods = lookup.load_fallback()
names = [f["name"] for f in foods]

st.subheader("Add a food")
col_food, col_grams, col_add = st.columns([3, 1.2, 1])

with col_food:
    selected_name = st.selectbox("Food", names, index=0)
selected = next(f for f in foods if f["name"] == selected_name)

with col_grams:
    grams = st.number_input(
        "Grams",
        min_value=1.0,
        max_value=2000.0,
        value=float(selected["default_grams"]),
        step=10.0,
        key=f"pick_grams_{selected_name}",
    )

preview = lookup.lookup_item(selected_name, grams, use_off=False)
with col_add:
    st.write("")
    st.write("")
    if st.button("➕ Add to meal", type="primary", use_container_width=True):
        item = {
            "id": uuid.uuid4().hex[:8],
            "name": selected_name,
            "grams": float(grams),
            "per100": {
                "kcal": selected["kcal"],
                "protein": selected["protein"],
                "carbs": selected["carbs"],
                "fat": selected["fat"],
            },
        }
        _recalc(item)
        cart.append(item)
        st.rerun()

if preview:
    st.caption(
        f"Preview: {preview['kcal']:.0f} kcal · "
        f"P {preview['protein']:.1f} g · C {preview['carbs']:.1f} g · F {preview['fat']:.1f} g"
    )

# --- cart ------------------------------------------------------------------
st.divider()
st.subheader("This meal")

if not cart:
    st.info("Nothing added yet.")
else:
    for item in list(cart):
        c1, c2, c3, c4 = st.columns([3, 1.5, 1.5, 0.6])
        c1.write(f"**{item['name']}**")
        new_grams = c2.number_input(
            "grams",
            min_value=1.0,
            max_value=2000.0,
            value=float(item["grams"]),
            step=10.0,
            key=f"g_{item['id']}",
            label_visibility="collapsed",
        )
        if abs(new_grams - item["grams"]) > 0.01:
            item["grams"] = float(new_grams)
            _recalc(item)
            st.session_state.baseline_corrections += 1
        c3.write(f"{item['kcal']:.0f} kcal")
        if c4.button("✕", key=f"rm_{item['id']}", help="Remove item"):
            cart.remove(item)
            st.session_state.baseline_corrections += 1
            st.rerun()

    total_kcal = sum(i["kcal"] for i in cart)
    st.markdown(f"**Meal total: {total_kcal:.0f} kcal**")

# --- save ------------------------------------------------------------------
st.divider()
meal_name = st.text_input("Meal name", value="Meal")

col_save, col_reset = st.columns([1, 1])
with col_save:
    if st.button("💾 Save meal", type="primary", disabled=not cart):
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

with col_reset:
    if st.button("🔄 Start over"):
        _reset()
        st.rerun()

# --- today's total ---------------------------------------------------------
totals = db.day_totals(user)
st.caption(f"Today so far: {totals['kcal']:.0f} kcal across {totals['meals']} meal(s).")
