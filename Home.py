"""DBES TPAS Form 6 - Student Evaluation of Teachers (standalone).

Students open a teacher's link (?t=<token>) and see only the evaluation form.
Everyone else sees the administrator login.
"""
import streamlit as st

st.set_page_config(page_title="DBES TPAS Form 6", page_icon="\U0001F4DD",
                   layout="wide")

import auth  # noqa: E402
import db as dbmod  # noqa: E402
import styles  # noqa: E402
from views import clearance, evaluate, results, settings_page, teachers  # noqa: E402

database = dbmod.get_db()
if not st.session_state.get("_schema_checked"):
    dbmod.ensure_schema(database)  # adds new columns after an update
    st.session_state["_schema_checked"] = True

token = st.query_params.get("t")
styles.inject(student=bool(token))
if token:
    evaluate.render(database, token)
    st.stop()

if not auth.admin_gate(database):
    st.stop()

PAGES = {
    "Teacher evaluations": teachers.render,
    "Results": results.render,
    "Clearance check": clearance.render,
    "Settings": settings_page.render,
}
with st.sidebar:
    st.markdown("### DBES TPAS Form 6")
    st.caption(f"Logged in as {st.session_state['admin_user']}")
    choice = st.radio("Menu", list(PAGES), label_visibility="collapsed")
    if st.button("Log out"):
        auth.logout()
        st.rerun()

try:
    PAGES[choice](database)
except Exception as exc:  # shown to the administrator only
    st.error(f"Something went wrong: {type(exc).__name__}: {exc}")
    st.caption("Send a screenshot of this message to your developer.")