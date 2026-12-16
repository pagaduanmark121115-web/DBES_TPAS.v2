"""Public student page: verify email, then rate the teacher (Form 6)."""
from __future__ import annotations

import logging
import secrets

import streamlit as st

import form6
import mailer
import repo
import security


STUDENT_NOTICE = [
    "**Dear Students,**",
    "As part of our continuous efforts to enhance the quality of education, you "
    "are required to participate in the evaluation of your subject teachers. This "
    "evaluation serves as a crucial tool in assessing instructional effectiveness "
    "and improving teaching strategies.",
    "Please be informed that completion of this evaluation is mandatory for the "
    "signing of your clearance. To ensure full participation, we ask for your "
    "name, and email records will be kept for reference. Rest assured that all "
    "responses will remain strictly confidential. Your personal information will "
    "never be used against you and will only be used for evaluation purposes.",
    "We encourage you to provide honest and constructive feedback, as your "
    "insights are essential in fostering a more effective learning environment.",
    "We value your honest feedback and appreciate your participation.",
]


def _show_notice():
    with st.container(border=True):
        for paragraph in STUDENT_NOTICE:
            st.markdown(paragraph)


def render(db, token):
    st.title("Student Evaluation of Teachers")
    st.caption("TPAS Form 6")

    ev = repo.get_evaluation_by_token(db, token)
    if not ev:
        st.error("This evaluation link is not valid. Please check the link or QR "
                 "code you were given.")
        return
    if not ev["is_open"]:
        st.warning("This evaluation is closed. Thank you.")
        return

    lines = [f"**Teacher:** {ev['teacher_name']}", f"**School:** {ev['school']}"]
    lines.append(f"**Subject:** {ev['subjects']}")
    lines.append(f"**SY:** {ev['sy']}")
    st.markdown("  \n".join(lines))

    def key(name):
        return f"{name}_{token}"

    if st.session_state.get(key("done")):
        st.success("Thank you! Your evaluation has been submitted.")
        return

    _show_notice()

    voter = st.session_state.get(key("voter"))
    if not voter:
        if repo.verification_required(db):
            _verify_step(db, ev, key)
        else:
            _email_only_step(db, ev, key)
    else:
        _form_step(db, ev, voter, key)


# ------------------------------------------ step 1 (no code): email only ----
def _email_only_step(db, ev, key):
    st.info(
        "Please type your email address. Each email address can evaluate a "
        "teacher **only once**. Your email address and name are never attached "
        "to your ratings or comments, and your teacher will never see who "
        "rated them."
    )
    email = st.text_input("Your email address", key=key("email_in"))
    if st.button("Continue", key=key("continue")):
        normalized = security.normalize_email(email)
        if not normalized:
            st.error("Please enter a valid email address.")
            return
        voter = security.voter_hash(repo.get_pepper(db), normalized, ev["id"])
        if repo.has_submitted(db, ev["id"], voter):
            st.warning("This email address has already been used to evaluate "
                       "this teacher. Each student can rate a teacher only once.")
            return
        st.session_state[key("voter")] = voter
        st.rerun()


# --------------------------------------------------------- step 1: email ----
def _verify_step(db, ev, key):
    st.info(
        "To make sure each student rates a teacher only once, please verify your "
        "email address. Your email address and name are never attached to your "
        "ratings or comments, and your teacher will never see who rated them."
    )
    email = st.text_input("Your email address", key=key("email_in"))
    pepper = repo.get_pepper(db)

    if st.button("Send verification code", key=key("send")):
        normalized = security.normalize_email(email)
        if not normalized:
            st.error("Please enter a valid email address.")
        else:
            voter = security.voter_hash(pepper, normalized, ev["id"])
            if repo.has_submitted(db, ev["id"], voter):
                st.warning("This email address has already been used to evaluate "
                           "this teacher. Each student can rate a teacher only once.")
            else:
                code = f"{secrets.randbelow(10**6):06d}"
                try:
                    repo.create_otp(db, ev["id"], voter, code, pepper)
                except repo.RateLimited:
                    st.error("Too many codes were requested. Please wait about "
                             "15 minutes and try again.")
                else:
                    _deliver_code(email.strip(), code, ev, voter, key)

    pending = st.session_state.get(key("pending"))
    if pending:
        code_in = st.text_input("Enter the 6-digit code sent to your email",
                                max_chars=6, key=key("code_in"))
        if st.button("Verify", key=key("verify")):
            result = repo.verify_otp(db, ev["id"], pending, code_in, pepper)
            if result == "ok":
                st.session_state[key("voter")] = pending
                st.session_state.pop(key("pending"), None)
                st.rerun()
            elif result == "bad":
                st.error("That code is not correct. Please try again.")
            elif result == "locked":
                st.error("Too many wrong attempts. Please request a new code.")
            else:
                st.error("That code has expired. Please request a new code.")


def _deliver_code(address, code, ev, voter, key):
    if mailer.dev_show_code():
        st.session_state[key("pending")] = voter
        st.warning(f"TESTING MODE - your code is {code}")
        return
    try:
        mailer.send_code(address, code, ev["teacher_name"])
    except mailer.MailNotConfigured:
        st.error("The email service is not set up yet. Please inform HR.")
    except Exception:
        logging.getLogger("dbes_tpas").exception("Verification email failed")
        st.error("The verification email could not be sent. Please check the "
                 "address and try again, or inform HR.")
    else:
        st.session_state[key("pending")] = voter
        st.success("A 6-digit code was sent to your email. It is valid for 10 "
                   "minutes. (Check your spam folder if you do not see it.)")


# --------------------------------------------------------- step 2: form ----
def _form_step(db, ev, voter, key):
    st.success("Email verified.")
    st.markdown(
        "**All items and both comments are required.**  \n"
        "Indicate agreement or disagreement with each of the following statements "
        "using this scale:  \n"
        + " &nbsp;·&nbsp; ".join(f"**{v}** - {label}" for v, label in form6.SCALE)
    )

    options = repo.section_options(ev)
    with st.form(key("form6")):
        student_name = st.text_input("Your full name (required)",
                                     key=key("student_name"), max_chars=80)
        st.caption("Your name is used only by HR to confirm that you completed "
                   "this evaluation when your clearance is signed at the end of "
                   "the school year. It is not shown to your teacher and it is "
                   "not attached to your ratings or comments.")
        section = None
        if options:
            section = st.radio(
                "Your section (choose one)", options, index=None, horizontal=True,
                key=key("section"),
                help="Used only to count how many students per section answered. "
                     "It is not shown to your teacher.")
        answers = _render_items(key)

        st.subheader(form6.COMMENT_HEADING)
        st.caption("Both boxes are required. Write each comment as a complete "
                   "sentence that makes sense.")
        c_strategy = st.text_area("Teaching Strategy (required)", max_chars=1500,
                                  key=key("c_strategy"))
        c_classroom = st.text_area("Classroom Management (required)", max_chars=1500,
                                   key=key("c_classroom"))
        submitted = st.form_submit_button("Submit evaluation", type="primary")

    if not submitted:
        return
    name_ok, name_value = form6.check_student_name(student_name)
    if not name_ok:
        st.error(name_value)
        return
    if options and section is None:
        st.error("Please choose your section.")
        return
    missing = [no for no in range(1, form6.N_ITEMS + 1) if answers.get(no) is None]
    if missing:
        st.error("Please rate every item. Not yet answered: "
                 + ", ".join(str(n) for n in missing))
        return
    problems = []
    for label, text in (("Teaching Strategy", c_strategy),
                        ("Classroom Management", c_classroom)):
        ok, message = form6.check_comment(text)
        if not ok:
            problems.append(f"**{label}:** {message}")
    if problems:
        st.error("Please fix your comments before submitting.\n\n"
                 + "\n\n".join(problems))
        return
    scores = [answers[no] for no in range(1, form6.N_ITEMS + 1)]
    try:
        repo.submit_response(db, ev["id"], voter, scores, c_strategy, c_classroom,
                             section=section or "", student_name=name_value)
    except repo.AlreadySubmitted:
        st.warning("You have already evaluated this teacher.")
        st.session_state[key("done")] = True
        st.rerun()
    except repo.EvaluationClosed:
        st.error("This evaluation was just closed.")
    except Exception:
        st.error("Your evaluation could not be saved. Please try again.")
    else:
        st.session_state[key("done")] = True
        st.rerun()


def _render_items(key):
    """Draws the 28 rating items (must be called inside the st.form)."""
    answers = {}
    no = 0
    for sec in form6.SECTIONS:
        st.subheader(f"{sec['code']}. {sec['title'].title()}")
        st.caption("The teacher…")
        for text in sec["items"]:
            no += 1
            answers[no] = st.radio(
                f"{no}. {text}",
                options=[v for v, _l in form6.SCALE],
                index=None,
                horizontal=True,
                format_func=lambda v: f"{v} - {form6.SCALE_LABELS[v]}",
                key=key(f"q{no}"),
            )
    return answers