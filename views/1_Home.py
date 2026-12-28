"""Today — calories left, macros and the meals of the day."""

from datetime import date

import streamlit as st

import config
import db
import ui

user = st.session_state["user_name"]
goal = db.get_goal(user) or config.DEFAULT_GOAL_KCAL

st.title(f"Hi {user}")
st.caption(date.today().strftime("%A, %d %B %Y"))
ui.day_card(db.day_totals(user), goal)

with st.container(horizontal=True):
    if st.button("Tell the AI what you ate", type="primary", icon=":material/chat:"):
        st.switch_page("views/2_Chat.py")
    if st.button("Add by hand", icon=":material/edit_note:"):
        st.switch_page("views/3_Baseline.py")

st.subheader("Today's meals")
meals = db.list_meals(user)
if not meals:
    with st.container(border=True):
        ui.empty_state("No meals yet", "Tell the AI what you ate, or add a meal by hand.")

for meal in meals:
    kcal = sum(item["kcal"] for item in meal["items"])
    with st.expander(f"**{meal['meal_name']}** · {kcal:,.0f} kcal · {meal['eaten_at'][11:16]}"):
        ui.food_table(meal["items"])
        if st.button("Delete this meal", key=f"del_{meal['id']}", icon=":material/delete:"):
            db.delete_meal(meal["id"])
            db.log_event(user, "delete", meal["input_type"], detail=meal["meal_name"])
            st.rerun()
