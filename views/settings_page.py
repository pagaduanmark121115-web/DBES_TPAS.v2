"""Admin page: app address, default school year, email status, password."""
from __future__ import annotations

import streamlit as st

import form6
import mailer
import repo
import security


def render(db):
    st.header("Settings")

    st.subheader("App address and school year")
    with st.form("settings"):
        base_url = st.text_input(
            "Web address of this app (used to build student links)",
            value=repo.get_setting(db, "base_url", ""),
            placeholder="https://your-app-name.streamlit.app")
        default_sy = st.text_input(
            "Default school year", value=repo.get_setting(db, "default_sy",
                                                          form6.default_sy()))
        if st.form_submit_button("Save"):
            repo.set_setting(db, "base_url", base_url.strip())
            repo.set_setting(db, "default_sy", default_sy.strip())
            st.success("Saved.")

    st.subheader("Email check for students")
    required = repo.verification_required(db)
    opt_off = "Students only type their email address (no code). One rating per email per teacher."
    opt_on = "Students must verify their email with a code sent to them."
    choice = st.radio("When students evaluate a teacher:", [opt_off, opt_on],
                      index=1 if required else 0)
    st.caption("Without a code, nothing proves the email belongs to the student, so "
               "a student could use a made-up or a classmate's email to rate more "
               "than once. Use the respondent counts per section on the Results "
               "page to check the numbers.")
    if st.button("Save email check setting"):
        repo.set_verification_required(db, choice == opt_on)
        st.success("Saved.")
        st.rerun()

    st.subheader("System status")
    st.write(f"**Database:** {db.kind}")
    if db.kind != "Turso":
        st.warning("Running on a local test file. Add TURSO_DATABASE_URL and "
                   "TURSO_AUTH_TOKEN to your secrets to use Turso.")
    if mailer.is_configured():
        st.write("**Email service:** configured")
    elif mailer.dev_show_code():
        st.warning("Email service is not configured. Testing mode is ON: the "
                   "verification code is shown on screen. Turn DEV_SHOW_CODE off "
                   "before real use.")
    elif repo.verification_required(db):
        st.error("Email service is not configured: students cannot verify. "
                 "Add the SMTP settings to your secrets, or switch off the code "
                 "check above.")
    else:
        st.write("**Email service:** not needed (code check is off)")

    if mailer.is_configured():
        with st.form("test_mail"):
            to = st.text_input("Send a test email to (your own address)")
            go_mail = st.form_submit_button("Send test email")
        if go_mail:
            if not to.strip():
                st.error("Please type an email address.")
            else:
                try:
                    mailer.send_test(to.strip())
                except Exception as exc:  # shown to the administrator only
                    st.error(f"Sending failed: {type(exc).__name__}: {exc}")
                else:
                    st.success("Test email sent. Check the inbox (and spam folder).")

    st.subheader("Change password")
    with st.form("change_pw", clear_on_submit=True):
        current = st.text_input("Current password", type="password")
        new1 = st.text_input("New password (at least 8 characters)", type="password")
        new2 = st.text_input("Confirm new password", type="password")
        go = st.form_submit_button("Change password")
    if go:
        user = st.session_state.get("admin_user")
        admin = repo.get_admin(db, user)
        if not admin or not security.verify_password(current, admin["password_hash"]):
            st.error("The current password is incorrect.")
        elif len(new1) < 8:
            st.error("The new password must be at least 8 characters.")
        elif new1 != new2:
            st.error("The new passwords do not match.")
        else:
            repo.set_admin_password(db, user, security.hash_password(new1))
            st.success("Password changed.")
