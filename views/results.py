"""Admin page: Form 6 results per teacher, grouped by level, with Word report."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import form6
import repo
import report

NOT_SET = "Not yet assigned"


def _fmt(mean):
    return "-" if mean is None else f"{mean:.2f}"


def render(db):
    st.header("Results")
    if not repo.verification_required(db):
        st.caption("Note: the email code check is OFF, so respondents are not "
                   "verified. Compare the respondent counts with your class lists.")
    evaluations = repo.list_evaluations(db)
    if not evaluations:
        st.info("No teachers yet.")
        return
    all_responses = repo.fetch_all_responses(db)

    groups = [(lvl, [e for e in evaluations if e["level"] == lvl])
              for lvl in form6.LEVELS]
    unassigned = [e for e in evaluations if e["level"] not in form6.LEVELS]
    if unassigned:
        groups.append((NOT_SET, unassigned))

    tabs = st.tabs([f"{name} ({len(items)})" for name, items in groups])
    for i, (tab, (name, items)) in enumerate(zip(tabs, groups)):
        with tab:
            _render_group(db, name, items, all_responses, f"lvl{i}")


def _render_group(db, name, items, all_responses, prefix):
    if name == NOT_SET:
        st.warning("These teachers have no level yet. Open **Teacher evaluations**, "
                   "choose the teacher, and under **Edit details** pick Junior High "
                   "School, Senior High School or College.")
    if not items:
        st.info(f"No teachers added yet for {name}.")
        return

    total = sum(len(all_responses.get(e["id"], [])) for e in items)
    s1, s2 = st.columns(2)
    s1.metric("Teachers", len(items))
    s2.metric("Responses", total)

    c1, c2 = st.columns(2)
    schools = ["All schools"] + sorted({e["school"] for e in items})
    sys_ = ["All school years"] + sorted({e["sy"] for e in items}, reverse=True)
    school_f = c1.selectbox("School", schools, key=f"{prefix}_school")
    sy_f = c2.selectbox("School year", sys_, key=f"{prefix}_sy")
    shown = [e for e in items
             if (school_f == "All schools" or e["school"] == school_f)
             and (sy_f == "All school years" or e["sy"] == sy_f)]
    if not shown:
        st.info("No teachers match this filter.")
        return

    rows = []
    for e in shown:
        res = form6.compute_results(all_responses.get(e["id"], []))
        rows.append({"Teacher": e["teacher_name"], "Subject": e["subjects"],
                     "School": e["school"], "SY": e["sy"],
                     "Respondents": res["n"],
                     "Overall mean": _fmt(res["overall_mean"]),
                     "Interpretation": res["overall_interpretation"]})
    st.subheader("All teachers (per subject, all sections pooled)")
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

    st.subheader("One teacher in detail")
    labels = {e["id"]: f"{e['teacher_name']} - {e['subjects']} - {e['school']} - "
                       f"SY {e['sy']}" for e in shown}
    chosen = st.selectbox("Teacher", options=list(labels), format_func=labels.get,
                          key=f"{prefix}_teacher")
    ev = next(e for e in shown if e["id"] == chosen)
    res = form6.compute_results(all_responses.get(ev["id"], []))

    if res["n"] == 0:
        st.info("No responses yet for this teacher.")
        return

    m1, m2, m3 = st.columns(3)
    m1.metric("Respondents", res["n"])
    m2.metric("Overall mean", _fmt(res["overall_mean"]))
    m3.metric("Interpretation", res["overall_interpretation"])

    counts = repo.section_counts(db, ev)
    if counts:
        st.markdown("**Respondents per section** (for your checking only; "
                    "not included in the report)")
        st.dataframe(pd.DataFrame(counts, columns=["Section", "Respondents"]),
                     hide_index=True)

    with st.expander("Students who completed this evaluation (for clearance)"):
        names = repo.clearance_list(db, ev["id"])
        st.caption("For HR only, in alphabetical order. Names are not linked to "
                   "ratings or comments and are not in the Word report.")
        df_names = pd.DataFrame(names, columns=["Student name", "Section"])
        st.dataframe(df_names, hide_index=True, use_container_width=True)
        st.download_button(
            "Download this list (CSV)",
            data=df_names.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"Clearance_{ev['teacher_name']}_{ev['subjects']}_{ev['sy']}.csv"
                      .replace(" ", "_"),
            mime="text/csv", key=f"{prefix}_clearance_csv")

    st.markdown("**Mean per section**")
    st.dataframe(pd.DataFrame([
        {"Section": f"{s['code']}. {s['title'].title()}", "Mean": _fmt(s["mean"]),
         "Verbal interpretation": s["interpretation"]} for s in res["sections"]
    ]), hide_index=True, use_container_width=True)

    with st.expander("Mean per item"):
        st.dataframe(pd.DataFrame([
            {"No.": it["no"], "Section": it["section"],
             "Item": f"The teacher {it['text']}", "Mean": _fmt(it["mean"]),
             "Interpretation": it["interpretation"]} for it in res["items"]
        ]), hide_index=True, use_container_width=True)

    st.markdown(f"**{form6.COMMENT_HEADING}** (verbatim)")
    for field, label in form6.COMMENT_FIELDS:
        st.markdown(f"*{label}*")
        comments = res["comments"][field]
        if not comments:
            st.caption("No comments.")
        for text in comments:
            st.markdown(f"- {text}")

    st.download_button(
        "Download Word report",
        data=report.build_report(ev, res),
        file_name=(f"TPAS_Form6_{ev['teacher_name']}_{ev['subjects']}_{ev['sy']}.docx"
                   .replace(" ", "_")),
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        type="primary",
        key=f"{prefix}_download",
    )

    with st.expander("How the verbal interpretation is set"):
        st.dataframe(pd.DataFrame([
            {"Scale": f"{v} - {label}", "Range of mean": f"{lo:.2f} - {hi:.2f}"}
            for (v, label), (lo, hi, _l) in zip(form6.SCALE, form6.INTERPRETATION)
        ]), hide_index=True)