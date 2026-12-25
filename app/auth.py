"""Password hashing and signed-in sessions.

A deployed copy of JobTrail holds a real job search, so every page that reads
or writes data sits behind a login. The parts here are deliberately small: the
standard library can hash a password and mint a session token, so a one-person
app does not need a third-party auth framework.
"""
import hashlib
import hmac
import os
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import LoginSession, User

COOKIE_NAME = "jobtrail_session"
SESSION_DAYS = 14
MIN_PASSWORD_LENGTH = 10

# scrypt work factors. n=2**14 with r=8 needs about 16 MiB of memory per hash,
# which is slow enough to make guessing expensive and fast enough for a login.
_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32, "maxmem": 64 * 1024 * 1024}

DbSession = Annotated[Session, Depends(get_session)]


def hash_password(password: str) -> str:
    """Hash a password with a fresh random salt, stored alongside the digest."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Check a password against a stored hash in constant time."""
    try:
        scheme, salt_hex, digest_hex = stored.split("$")
        salt = bytes.fromhex(salt_hex)
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return hmac.compare_digest(digest.hex(), digest_hex)


def password_problem(password: str, confirmation: str) -> str | None:
    """Return why a new password is unusable, or None when it is fine."""
    if password != confirmation:
        return "The two passwords do not match."
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Use at least {MIN_PASSWORD_LENGTH} characters."
    return None


def _token_digest(token: str) -> str:
    """Hash a session token before storing it.

    The database keeps only the hash, so a leaked database backup does not hand
    anyone a working session; the raw token lives in the browser cookie alone.
    """
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(session: Session, user: User) -> str:
    """Create a login session for the user and return the raw cookie token."""
    token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    session.add(
        LoginSession(
            token_hash=_token_digest(token),
            user_id=user.id,
            created_at=now,
            expires_at=now + timedelta(days=SESSION_DAYS),
        )
    )
    session.commit()
    return token


def end_session(session: Session, token: str | None) -> None:
    """Delete one login session, so signing out cannot be undone with the cookie."""
    if not token:
        return
    record = session.get(LoginSession, _token_digest(token))
    if record is not None:
        session.delete(record)
        session.commit()


def user_count(session: Session) -> int:
    """How many accounts exist. Zero means the app still needs its first one."""
    return len(session.scalars(select(User.id)).all())


def cookie_is_secure(request: Request) -> bool:
    """Send the cookie over HTTPS only, unless the request itself is plain HTTP.

    Deployed behind a proxy the scheme arrives as https, so the flag turns
    itself on in production without any configuration. COOKIE_SECURE=1 forces
    it on regardless.
    """
    if os.getenv("COOKIE_SECURE") == "1":
        return True
    return request.url.scheme == "https"


def current_user(
    session: DbSession,
    jobtrail_session: Annotated[str | None, Cookie()] = None,
) -> User | None:
    """The signed-in user for this request, or None when nobody is signed in."""
    if not jobtrail_session:
        return None

    record = session.get(LoginSession, _token_digest(jobtrail_session))
    if record is None:
        return None

    # SQLite hands back a naive datetime; compare in UTC either way.
    expires_at = record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= datetime.now(UTC):
        session.delete(record)
        session.commit()
        return None

    return session.get(User, record.user_id)


def require_user(user: Annotated[User | None, Depends(current_user)]) -> User:
    """Guard a route: anyone not signed in is sent to the login page."""
    if user is None:
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    return user


CurrentUser = Annotated[User, Depends(require_user)]
MaybeUser = Annotated[User | None, Depends(current_user)]
