"""Admin page: create teacher evaluation links and manage them."""
from __future__ import annotations

from io import BytesIO

import pandas as pd
import streamlit as st

import form6
import repo


def _detect_base_url():
    """The address the administrator is currently using, e.g.
    http://localhost:8501 or https://your-app.streamlit.app"""
    try:
        headers = st.context.headers
        host = headers.get("Host") or headers.get("host")
        if not host:
            return ""
        proto = headers.get("X-Forwarded-Proto") or (
            "http" if host.startswith(("localhost", "127.0.0.1")) else "https")
        return f"{proto.split(',')[0].strip()}://{host}"
    except Exception:
        return ""


def build_link(db, token):
    base = repo.get_setting(db, "base_url", "").strip() or _detect_base_url()
    base = base.rstrip("/")
    return f"{base}/?t={token}" if base else f"?t={token}"


def _qr_png(text):
    try:
        import qrcode
    except ImportError:
        return None
    img = qrcode.make(text)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def render(db):
    st.header("Teacher evaluations")
    evaluations = repo.list_evaluations(db)

    if not repo.get_setting(db, "base_url", "").strip():
        st.info("Links are built from the address you are using right now. "
                "Students can only open them if this app is deployed online. "
                "To always use a fixed address, set it under **Settings**.")

    with st.expander("Add a teacher", expanded=not evaluations):
        with st.form("add_teacher", clear_on_submit=True):
            name = st.text_input("Teacher's full name")
            school = st.selectbox("School", form6.DBES_SCHOOLS)
            level = st.selectbox("Level", form6.LEVELS)
            subjects = st.text_input(
                "Subject (shown to students; one link per subject, results are "
                "pooled across all sections)")
            sections = st.text_input(
                "Section(s) handled, separated by commas (students tick their own "
                "section from this list; used only to count respondents per "
                "section, never shown in reports)")
            sy = st.text_input("School year (SY)",
                               value=repo.get_setting(db, "default_sy",
                                                      form6.default_sy()))
            go = st.form_submit_button("Create evaluation link")
        if go:
            try:
                repo.create_evaluation(db, name, school, subjects, sections, sy,
                                       level)
            except ValueError as exc:
                st.error(str(exc))
            else:
                st.success(f"Link created for {name.strip()}.")
                st.rerun()

    if not evaluations:
        st.info("No teachers yet. Add one above.")
        return

    df = pd.DataFrame([
        {"Teacher": e["teacher_name"], "Level": e["level"] or "(not set)",
         "School": e["school"], "SY": e["sy"],
         "Subject": e["subjects"], "Section(s) (internal)": e["sections"],
         "Responses": e["response_count"],
         "Status": "Open" if e["is_open"] else "Closed"}
        for e in evaluations
    ])
    st.dataframe(df, hide_index=True, use_container_width=True)

    st.subheader("Manage one teacher")
    labels = {e["id"]: f"{e['teacher_name']} - {e['subjects']} - "
                       f"{e['level'] or 'level not set'} - {e['school']} - "
                       f"SY {e['sy']}" for e in evaluations}
    chosen = st.selectbox("Teacher", options=list(labels), format_func=labels.get)
    ev = next(e for e in evaluations if e["id"] == chosen)

    link = build_link(db, ev["token"])
    st.markdown("**Student link**")
    st.code(link, language=None)
    png = _qr_png(link)
    if png:
        st.image(png, width=180, caption="QR code for this link")
        st.download_button("Download QR code", png,
                           file_name=f"QR_{ev['teacher_name']}_{ev['subjects']}.png".replace(" ", "_"),
                           mime="image/png")
    else:
        st.caption("Install the `qrcode[pil]` package to show a QR code here.")

    c1, c2 = st.columns(2)
    with c1:
        if ev["is_open"]:
            if st.button("Close evaluation (stop accepting responses)"):
                repo.set_open(db, ev["id"], False)
                st.rerun()
        else:
            if st.button("Re-open evaluation"):
                repo.set_open(db, ev["id"], True)
                st.rerun()

    with st.expander("Edit details"):
        with st.form(f"edit_{ev['id']}"):
            name = st.text_input("Teacher's full name", value=ev["teacher_name"])
            idx = (form6.DBES_SCHOOLS.index(ev["school"])
                   if ev["school"] in form6.DBES_SCHOOLS else 0)
            school = st.selectbox("School", form6.DBES_SCHOOLS, index=idx)
            lv_idx = (form6.LEVELS.index(ev["level"])
                      if ev["level"] in form6.LEVELS else 0)
            level = st.selectbox("Level", form6.LEVELS, index=lv_idx)
            subjects = st.text_input("Subject", value=ev["subjects"])
            sections = st.text_input("Section(s) handled, separated by commas",
                                     value=ev["sections"])
            sy = st.text_input("School year (SY)", value=ev["sy"])
            save = st.form_submit_button("Save changes")
        if save:
            try:
                repo.update_evaluation(db, ev["id"], name, school, subjects,
                                       sections, sy, level)
            except ValueError as exc:
                st.error(str(exc))
            else:
                st.success("Saved.")
                st.rerun()

    with st.expander("Delete this teacher's evaluation"):
        st.warning(f"This permanently deletes the link and all "
                   f"{ev['response_count']} response(s).")
        confirm = st.checkbox("Yes, delete it", key=f"confirm_del_{ev['id']}")
        if st.button("Delete", disabled=not confirm):
            repo.delete_evaluation(db, ev["id"])
            st.rerun()