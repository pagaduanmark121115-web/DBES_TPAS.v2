# DBES TPAS Form 6 (DBES_TPAS.v2)

Standalone student evaluation of teachers using the plain TPAS Form 6
(28 items in sections A-D, plus E. comments). Streamlit + Turso.

## Run it on your computer
1. Open the folder in VS Code, then open a terminal in it.
2. `python -m venv .venv` then `.venv\Scripts\activate`
3. `pip install -r requirements.txt`
4. Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and fill it in.
   (For a quick test you can put `DEV_SHOW_CODE = "true"` and skip the SMTP lines;
   with no Turso lines it uses a local test file.)
5. `streamlit run Home.py`
6. First screen = create the administrator account. Then: Settings -> enter the app
   address -> Teacher evaluations -> add a teacher -> copy the link / QR code.

## New Turso database
    turso db create dbes-tpas-v2
    turso db show dbes-tpas-v2 --url
    turso db tokens create dbes-tpas-v2

## Tests
    pip install pytest
    python -m pytest -q
