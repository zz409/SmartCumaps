"""Account identity primitives: password hashing, tokens and request identity."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from contextvars import ContextVar, Token

PBKDF2_ITERATIONS = 160_000
TOKEN_TTL_DAYS = 30
USERNAME_PATTERN = re.compile(r"^[a-z0-9_]{3,20}$")
RESERVED_USERNAMES = frozenset({"mailbot", "campus_notice"})

# The active username for user-facing requests.  Public helpers fall back to the
# legacy "me" owner when no account context is present (e.g. old unit tests or
# administrator endpoints that intentionally operate across all owners).
_current_username: ContextVar[str | None] = ContextVar(
    "smartcumaps_current_username", default=None
)


def set_current_username(username: str) -> Token[str | None]:
    return _current_username.set(username)


def reset_current_username(token: Token[str | None]) -> None:
    _current_username.reset(token)


def current_username() -> str | None:
    return _current_username.get()


def actor_or_legacy(username: str | None = None) -> str:
    """Resolve the owner name for a scoped data operation."""
    if username is not None:
        return username
    return _current_username.get() or "me"


def normalize_username(value: str) -> str:
    return (value or "").strip().lower()


def validate_username(value: str) -> str:
    username = normalize_username(value)
    if not USERNAME_PATTERN.fullmatch(username):
        raise ValueError("账号需为 3–20 位字母、数字或下划线")
    if username in RESERVED_USERNAMES:
        raise ValueError("该账号为系统保留账号，请换一个")
    return username


def validate_password(value: str) -> str:
    password = value or ""
    if not 6 <= len(password) <= 64:
        raise ValueError("密码长度需为 6–64 位")
    return password


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS
    )
    return (
        f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"
    )


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt_hex, digest_hex = encoded.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iterations),
        )
    except (AttributeError, TypeError, ValueError):
        return False
    return hmac.compare_digest(actual, expected)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
