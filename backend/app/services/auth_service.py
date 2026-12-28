"""Accounts and sessions: scrypt password hashes and revocable opaque tokens."""
import base64
import hashlib
import hmac
import secrets
import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from app.core.config import settings
from app.core.database import Database

# An OWASP-recommended scrypt setting that needs 32 MB per hash.
_N, _R, _P = 2**15, 8, 3
_MAXMEM = 64 * 1024 * 1024
# At most two hashes at once, so that a burst of sign-ins cannot exhaust memory.
_hash_slots = threading.BoundedSemaphore(2)
# A request waits only briefly for its turn, and only a few may wait, so that a
# flood of sign-ins cannot hold every worker thread.
_hash_queue = threading.BoundedSemaphore(16)
HASH_WAIT_SECONDS = 2.0


class EmailTakenError(Exception):
    pass


class ServerBusyError(Exception):
    pass


@dataclass(frozen=True)
class User:
    id: str
    email: str


def _scrypt(password: str, salt: bytes) -> bytes:
    if not _hash_queue.acquire(blocking=False):
        raise ServerBusyError
    try:
        if not _hash_slots.acquire(timeout=HASH_WAIT_SECONDS):
            raise ServerBusyError
        try:
            return hashlib.scrypt(
                password.encode("utf-8"), salt=salt, n=_N, r=_R, p=_P, maxmem=_MAXMEM, dklen=32
            )
        finally:
            _hash_slots.release()
    finally:
        _hash_queue.release()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = _scrypt(password, salt)
    return f"{base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    salt, digest = (base64.b64decode(part) for part in stored.split("$"))
    return hmac.compare_digest(_scrypt(password, salt), digest)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def normalise_email(email: str) -> str:
    return email.strip().lower()


class AuthService:
    def __init__(self, db: Database) -> None:
        self._db = db
        # Checked when the email is unknown, so both cases take the same time.
        self._dummy_hash = hash_password(secrets.token_urlsafe(16))

    def register(self, email: str, password: str) -> User:
        user = User(id=str(uuid.uuid4()), email=normalise_email(email))
        try:
            with self._db.connect() as conn:
                conn.execute(
                    "INSERT INTO users VALUES (?, ?, ?, ?)",
                    (user.id, user.email, hash_password(password),
                     datetime.now(timezone.utc).isoformat()),
                )
        except sqlite3.IntegrityError as exc:
            raise EmailTakenError(user.email) from exc
        return user

    def authenticate(self, email: str, password: str) -> Optional[User]:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE email = ?", (normalise_email(email),)
            ).fetchone()
        matches = verify_password(password, row["password_hash"] if row else self._dummy_hash)
        return User(row["id"], row["email"]) if row and matches else None

    def create_session(self, user: User) -> str:
        token = secrets.token_urlsafe(32)
        now = time.time()
        with self._db.connect() as conn:
            conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
            conn.execute(
                "INSERT INTO sessions VALUES (?, ?, ?)",
                (_hash_token(token), user.id, now + settings.session_days * 86400),
            )
        return token

    def user_for_token(self, token: str) -> Optional[User]:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT users.id, users.email FROM sessions "
                "JOIN users ON users.id = sessions.user_id "
                "WHERE token_hash = ? AND expires_at > ?",
                (_hash_token(token), time.time()),
            ).fetchone()
        return User(row["id"], row["email"]) if row else None

    def end_session(self, token: str) -> None:
        with self._db.connect() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash_token(token),))

    def set_password(self, email: str, password: str) -> bool:
        """Change a password and sign the user out everywhere."""
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT id FROM users WHERE email = ?", (normalise_email(email),)
            ).fetchone()
            if row is None:
                return False
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (hash_password(password), row["id"]),
            )
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (row["id"],))
        return True
