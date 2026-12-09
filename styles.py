"""Readable look for every screen size: black text on an off-white page,
larger type, and big tap-friendly rating choices (stacked on phones)."""
import streamlit as st

CSS = """
<style>
/* ---- readable text ---- */
html, body, [data-testid="stAppViewContainer"] { font-size: 17px; }
[data-testid="stMarkdownContainer"] p,
[data-testid="stMarkdownContainer"] li {
    font-size: 1.05rem; line-height: 1.6; color: #111111;
}
[data-testid="stWidgetLabel"] p {
    font-size: 1.1rem; font-weight: 600; line-height: 1.5; color: #111111;
}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {
    color: #3a3a3a; font-size: 0.95rem;
}
h1 { font-size: clamp(1.6rem, 5vw, 2.3rem) !important; color: #111111; }
h2 { font-size: clamp(1.35rem, 4vw, 1.8rem) !important; color: #111111; }
h3 { font-size: clamp(1.15rem, 3.5vw, 1.45rem) !important; color: #111111; }
input, textarea { font-size: 1.05rem !important; color: #111111 !important; }
.block-container { padding-top: 2.5rem; padding-bottom: 5rem; }

/* ---- rating choices (main area only, not the admin menu) ---- */
[data-testid="stMain"] [data-testid="stRadio"],
section.main [data-testid="stRadio"] {
    padding: 0.8rem 0 1rem; border-bottom: 1px solid #ddd8ca;
}
[data-testid="stMain"] [data-testid="stRadio"] [role="radiogroup"],
section.main [data-testid="stRadio"] [role="radiogroup"] {
    gap: 0.5rem; flex-wrap: wrap;
}
[data-testid="stMain"] [data-testid="stRadio"] [role="radiogroup"] label,
section.main [data-testid="stRadio"] [role="radiogroup"] label {
    background: #ffffff; border: 1px solid #b9b3a1; border-radius: 10px;
    padding: 0.45rem 0.85rem; min-height: 44px; margin: 0; align-items: center;
}
[data-testid="stMain"] [data-testid="stRadio"] [role="radiogroup"] label p,
section.main [data-testid="stRadio"] [role="radiogroup"] label p {
    font-size: 1rem; font-weight: 500; color: #111111;
}
[data-testid="stMain"] [data-testid="stRadio"] [role="radiogroup"] label:has(input:checked),
section.main [data-testid="stRadio"] [role="radiogroup"] label:has(input:checked) {
    background: #e3efe3; border-color: #2e7d32;
}

/* ---- phones: stack the choices, one per line ---- */
@media (max-width: 640px) {
    html, body, [data-testid="stAppViewContainer"] { font-size: 16px; }
    .block-container { padding-left: 1rem; padding-right: 1rem; }
    [data-testid="stMain"] [data-testid="stRadio"] [role="radiogroup"],
    section.main [data-testid="stRadio"] [role="radiogroup"] {
        flex-direction: column; align-items: stretch;
    }
    [data-testid="stMain"] [data-testid="stRadio"] [role="radiogroup"] label,
    section.main [data-testid="stRadio"] [role="radiogroup"] label { width: 100%; }
}
</style>
"""

STUDENT_CSS = """
<style>
/* students: a centred column that is comfortable to read on a laptop */
.block-container { max-width: 860px; margin-left: auto; margin-right: auto; }
</style>
"""


def inject(student=False):
    st.markdown(CSS, unsafe_allow_html=True)
    if student:
        st.markdown(STUDENT_CSS, unsafe_allow_html=True)
