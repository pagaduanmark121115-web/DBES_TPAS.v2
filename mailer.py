"""Sends the email verification code over SMTP.

Settings (in .streamlit/secrets.toml, Streamlit Secrets or environment variables):
    SMTP_HOST, SMTP_PORT (587 = STARTTLS, 465 = SSL), SMTP_USER, SMTP_PASSWORD,
    SMTP_FROM (optional, defaults to SMTP_USER)
"""
from __future__ import annotations

import smtplib
from email.message import EmailMessage

from db import get_secret


class MailNotConfigured(Exception):
    pass


def is_configured():
    return bool(get_secret("SMTP_HOST") and get_secret("SMTP_USER")
                and get_secret("SMTP_PASSWORD"))


def dev_show_code():
    """Testing only: show the code on screen instead of emailing it."""
    return str(get_secret("DEV_SHOW_CODE", "")).strip().lower() in ("1", "true", "yes")


def _deliver(msg):
    if not is_configured():
        raise MailNotConfigured()
    host = get_secret("SMTP_HOST").strip()
    port = int(str(get_secret("SMTP_PORT", "587")).strip())
    user = get_secret("SMTP_USER").strip()
    # Google shows app passwords in groups of four with spaces; remove them.
    password = get_secret("SMTP_PASSWORD").replace(" ", "").strip()
    sender = (get_secret("SMTP_FROM") or user).strip()
    msg["From"] = sender

    def attempt(p):
        if p == 465:
            with smtplib.SMTP_SSL(host, p, timeout=20) as smtp:
                smtp.login(user, password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(host, p, timeout=20) as smtp:
                smtp.ehlo()
                smtp.starttls()
                smtp.ehlo()
                smtp.login(user, password)
                smtp.send_message(msg)

    # If the server drops the connection on the chosen port, try the other
    # standard port (587 <-> 465) before giving up.
    other = 465 if port != 465 else 587
    try:
        attempt(port)
    except (smtplib.SMTPServerDisconnected, ConnectionError, TimeoutError, OSError) as first:
        try:
            attempt(other)
        except smtplib.SMTPAuthenticationError:
            raise
        except Exception as second:
            raise RuntimeError(
                f"Port {port} failed ({type(first).__name__}: {first}); "
                f"port {other} failed ({type(second).__name__}: {second}). "
                f"Settings read: host='{host}', user='{user}', "
                f"password length={len(password)}") from second


def send_code(to_address, code, teacher_name):
    msg = EmailMessage()
    msg["Subject"] = "Your DBES teacher evaluation verification code"
    msg["To"] = to_address
    msg.set_content(
        f"Your verification code is: {code}\n\n"
        f"Use it to continue the student evaluation of {teacher_name}. "
        "The code is valid for 10 minutes.\n\n"
        "If you did not request this, you can ignore this email.\n\n"
        "- Diocese of Bayombong Educational System, Human Resource"
    )
    _deliver(msg)


def send_test(to_address):
    """Administrator test: raises the real error if sending fails."""
    msg = EmailMessage()
    msg["Subject"] = "DBES TPAS Form 6 - test email"
    msg["To"] = to_address
    msg.set_content("This is a test email from the DBES TPAS Form 6 app. "
                    "Email sending works.")
    _deliver(msg)
