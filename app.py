"""Calorie Tracker — start file: page menu, sidebar and shared look.

Run with:  streamlit run app.py
"""

import streamlit as st

import config
import db
import ui

st.set_page_config(page_title="Calorie Tracker", page_icon="🥗", layout="centered")
db.init_db()
ui.apply_style()

# The folder is not called "pages": Streamlit treats that name specially, and direct
# links to a page would then show "Page not found" after a restart.
page = st.navigation(
    [
        st.Page("views/1_Home.py", title="Today", icon=":material/today:", url_path="today", default=True),
        st.Page("views/2_Chat.py", title="AI chat", icon=":material/chat:", url_path="chat"),
        st.Page("views/3_Baseline.py", title="Add by hand", icon=":material/edit_note:", url_path="baseline"),
    ]
)

# --- sidebar: profile + goal, on every page ---------------------------------
with st.sidebar:
    existing_users = db.list_users()
    default_name = st.session_state.get("user_name") or (
        existing_users[0] if existing_users else "Test user"
    )
    name = st.text_input("Your name", value=default_name)
    user = (name or "").strip() or "anonymous"
    st.session_state["user_name"] = user

    new_goal = st.number_input(
        "Daily goal (kcal)",
        min_value=800,
        max_value=5000,
        value=int(db.get_goal(user) or config.DEFAULT_GOAL_KCAL),
        step=50,
        key=f"goal_{user}",
    )
    if st.button("Save goal", width="stretch"):
        db.set_goal(user, int(new_goal))
        st.toast("Goal saved")

    st.caption("Food nutrition data from TempoLife (tempolife.app), CC-BY-4.0.")

page.run()
