"""Sends the email verification code over SMTP.

Settings (in .streamlit/secrets.toml or environment variables):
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


def send_code(to_address, code, teacher_name):
    if not is_configured():
        raise MailNotConfigured()
    host = get_secret("SMTP_HOST")
    port = int(get_secret("SMTP_PORT", "587"))
    user = get_secret("SMTP_USER")
    password = get_secret("SMTP_PASSWORD")
    sender = get_secret("SMTP_FROM", user)

    msg = EmailMessage()
    msg["Subject"] = "Your DBES teacher evaluation verification code"
    msg["From"] = sender
    msg["To"] = to_address
    msg.set_content(
        f"Your verification code is: {code}\n\n"
        f"Use it to continue the student evaluation of {teacher_name}. "
        "The code is valid for 10 minutes.\n\n"
        "If you did not request this, you can ignore this email.\n\n"
        "- Diocese of Bayombong Educational System, Human Resource"
    )
    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=20) as smtp:
            smtp.login(user, password)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=20) as smtp:
            smtp.starttls()
            smtp.login(user, password)
            smtp.send_message(msg)
