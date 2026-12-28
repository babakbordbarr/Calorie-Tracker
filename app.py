"""Calorie Tracker — home page.

Run with:  streamlit run app.py
"""

from datetime import date

import pandas as pd
import streamlit as st

import config
import db

st.set_page_config(page_title="Calorie Tracker", page_icon="🥗", layout="wide")
db.init_db()

# --- sidebar: profile + goal ----------------------------------------------
st.sidebar.title("🥗 Calorie Tracker")

existing_users = db.list_users()
default_name = st.session_state.get("user_name") or (
    existing_users[0] if existing_users else "Test user"
)
name = st.sidebar.text_input("Your name", value=default_name)
user = (name or "anonymous").strip()
st.session_state["user_name"] = user

current_goal = db.get_goal(user) or config.DEFAULT_GOAL_KCAL
new_goal = st.sidebar.number_input(
    "Daily goal (kcal)",
    min_value=800,
    max_value=5000,
    value=int(current_goal),
    step=50,
    key=f"goal_{user}",
)
if st.sidebar.button("Save goal"):
    db.set_goal(user, int(new_goal))
    st.sidebar.success("Goal saved")

st.sidebar.divider()
st.sidebar.caption(
    "Pages: **Baseline logger** (no AI). Text and photo logging arrive in the next milestones."
)

# --- main: today's summary -------------------------------------------------
goal = db.get_goal(user) or config.DEFAULT_GOAL_KCAL
totals = db.day_totals(user)
remaining = goal - totals["kcal"]

st.title(f"Hi {user} 👋")
st.caption(f"Today · {date.today().strftime('%A, %d %B %Y')}")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Calories", f"{totals['kcal']:.0f} kcal", f"{remaining:+.0f} left")
c2.metric("Protein", f"{totals['protein']:.0f} g")
c3.metric("Carbs", f"{totals['carbs']:.0f} g")
c4.metric("Fat", f"{totals['fat']:.0f} g")

progress = min(totals["kcal"] / goal, 1.0) if goal else 0.0
st.progress(progress, text=f"{totals['kcal']:.0f} / {goal} kcal")

st.divider()
st.subheader("Today's meals")

meals = db.list_meals(user)
if not meals:
    st.info("No meals logged yet today. Open **Baseline logger** in the sidebar to add one.")
else:
    for meal in meals:
        meal_kcal = sum(item["kcal"] for item in meal["items"])
        time_str = meal["eaten_at"][11:16]
        header = f"{meal['meal_name']} — {meal_kcal:.0f} kcal · {meal['input_type']} · {time_str}"
        with st.expander(header):
            frame = pd.DataFrame(
                [
                    {
                        "Item": item["name"],
                        "Portion (g)": item["grams"],
                        "kcal": item["kcal"],
                        "Protein (g)": item["protein"],
                        "Carbs (g)": item["carbs"],
                        "Fat (g)": item["fat"],
                        "Source": item["source"],
                    }
                    for item in meal["items"]
                ]
            )
            st.dataframe(frame, hide_index=True, use_container_width=True)
            if st.button("Delete this meal", key=f"del_{meal['id']}"):
                db.delete_meal(meal["id"])
                db.log_event(user, "delete", meal["input_type"], detail=meal["meal_name"])
                st.rerun()
