"""Password hashing (PBKDF2), server-side sessions in an HttpOnly cookie, login throttling."""
import hashlib
import hmac
import os
import secrets
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request, Response

from .db import connect

COOKIE = "cashpilot_session"
ITERATIONS = 600_000
_attempts: dict[str, list[float]] = defaultdict(list)


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    return hmac.compare_digest(hash_password(password, bytes.fromhex(stored.split("$")[0])), stored)


DUMMY_HASH = hash_password("not-a-real-password")


def throttle(key: str, limit: int = 10, window: int = 300) -> None:
    now = time.monotonic()
    recent = [t for t in _attempts[key] if now - t < window]
    if len(recent) >= limit:
        raise HTTPException(429, "Too many attempts. Please wait a few minutes.")
    _attempts[key] = recent + [now]


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(con, response: Response, user_id: int) -> None:
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(days=7)
    con.execute("INSERT INTO sessions VALUES(?,?,?)", (_digest(token), user_id, expires.isoformat()))
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", max_age=7 * 86400,
                        secure=os.getenv("COOKIE_SECURE", "false").lower() == "true")


def end_session(request: Request, response: Response) -> None:
    with connect() as con:
        con.execute("DELETE FROM sessions WHERE token_hash=?", (_digest(request.cookies.get(COOKIE, "")),))
    response.delete_cookie(COOKIE)


def current_user(request: Request) -> dict:
    token = request.cookies.get(COOKIE)
    if token:
        with connect() as con:
            row = con.execute(
                "SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires_at>?",
                (_digest(token), datetime.now(timezone.utc).isoformat())).fetchone()
        if row:
            return dict(row)
    raise HTTPException(401, "Please sign in.")
