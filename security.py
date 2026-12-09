"""Password hashing, email normalisation and anonymous voter hashes."""
from __future__ import annotations

import hashlib
import hmac
import os
import re

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ------------------------------------------------------------ passwords ----
def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_hex, digest_hex = stored.split("$")
        if scheme != "scrypt":
            return False
        digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex),
                                n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


# --------------------------------------------------------------- emails ----
def normalize_email(email):
    """Lower-case the address and remove tricks that give one inbox many
    addresses (+tags, and dots in Gmail). Returns None if it is not an email."""
    e = (email or "").strip().lower()
    if len(e) > 254 or not _EMAIL_RE.match(e):
        return None
    local, domain = e.rsplit("@", 1)
    local = local.split("+", 1)[0]
    if domain in ("gmail.com", "googlemail.com"):
        local = local.replace(".", "")
        domain = "gmail.com"
    if not local:
        return None
    return f"{local}@{domain}"


def voter_hash(pepper: str, normalized_email: str, evaluation_id: int) -> str:
    """One-way id of (student, teacher evaluation). The email itself is never
    stored, and the answers are not linked to this value."""
    msg = f"{evaluation_id}:{normalized_email}".encode()
    return hmac.new(pepper.encode(), msg, hashlib.sha256).hexdigest()


def code_hash(pepper: str, voter: str, code: str) -> str:
    msg = f"otp:{voter}:{code}".encode()
    return hmac.new(pepper.encode(), msg, hashlib.sha256).hexdigest()
