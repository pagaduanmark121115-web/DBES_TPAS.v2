"""Administrator login (first-run account creation + login)."""
from __future__ import annotations

import time

import streamlit as st

import repo
import security

MAX_FAILS = 5
LOCK_SECONDS = 300


def logout():
    st.session_state.pop("admin_user", None)


def admin_gate(db) -> bool:
    """Returns True when an administrator is logged in; otherwise draws the
    first-run or login screen and returns False."""
    if st.session_state.get("admin_user"):
        return True

    st.title("DBES TPAS Form 6")
    st.caption("Student Evaluation of Teachers - administrator")

    if repo.admin_count(db) == 0:
        st.subheader("First-time setup: create the administrator account")
        with st.form("create_admin"):
            username = st.text_input("Username")
            pw1 = st.text_input("Password (at least 8 characters)", type="password")
            pw2 = st.text_input("Confirm password", type="password")
            submitted = st.form_submit_button("Create account")
        if submitted:
            if not username.strip():
                st.error("Please enter a username.")
            elif len(pw1) < 8:
                st.error("The password must be at least 8 characters.")
            elif pw1 != pw2:
                st.error("The passwords do not match.")
            elif repo.admin_count(db) != 0:
                st.error("An account already exists. Please log in.")
            else:
                repo.create_admin(db, username.strip(), security.hash_password(pw1))
                st.session_state["admin_user"] = username.strip()
                st.rerun()
        return False

    locked_until = st.session_state.get("login_locked_until", 0)
    if time.time() < locked_until:
        st.error("Too many failed attempts. Please wait a few minutes and try again.")
        return False

    with st.form("login"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Log in")
    if submitted:
        admin = repo.get_admin(db, username.strip())
        if admin and security.verify_password(password, admin["password_hash"]):
            st.session_state["admin_user"] = admin["username"]
            st.session_state["login_fails"] = 0
            st.rerun()
        fails = st.session_state.get("login_fails", 0) + 1
        st.session_state["login_fails"] = fails
        if fails >= MAX_FAILS:
            st.session_state["login_locked_until"] = time.time() + LOCK_SECONDS
            st.session_state["login_fails"] = 0
        st.error("Incorrect username or password.")
    return False
