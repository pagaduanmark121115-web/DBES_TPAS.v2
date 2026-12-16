"""Admin page: has this student completed the teacher evaluations? (clearance)"""
from __future__ import annotations

import pandas as pd
import streamlit as st

import repo


def render(db):
    st.header("Clearance check")
    st.caption("Type part of a student's name to see which teachers that student "
               "has evaluated. For HR use only; this page is not part of any report.")
    text = st.text_input("Student name (at least 2 letters)")
    if not text.strip():
        return
    rows = repo.find_student(db, text)
    if not rows:
        st.info("No student with that name has completed an evaluation yet.")
        return
    df = pd.DataFrame([
        {"Student name": r["student_name"], "Section": r["section"],
         "Teacher": r["teacher_name"], "Subject": r["subjects"],
         "Level": r["level"] or "(not set)", "School": r["school"], "SY": r["sy"]}
        for r in rows
    ])
    st.dataframe(df, hide_index=True, use_container_width=True)
    st.caption(f"{len(df)} completed evaluation(s) found. If a student's name is "
               "not listed for a teacher, that student has not evaluated that "
               "teacher yet (or typed the name differently).")
    st.download_button("Download this result (CSV)",
                       data=df.to_csv(index=False).encode("utf-8-sig"),
                       file_name="Clearance_check.csv", mime="text/csv")
