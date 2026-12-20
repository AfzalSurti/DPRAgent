"""Logins: bcrypt password hashes, a signed JWT in an httpOnly cookie.

Access levels (User.access): admin > dgm > pm > member > field.
Discipline roles (LA, Traffic, ...) are separate and live in the roles tables.
"""
import time
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .config import JWT_SECRET, SESSION_DAYS
from .db import get_db
from .models import User

COOKIE = "dpr_session"
RANK = {"field": 0, "member": 1, "pm": 2, "dgm": 3, "admin": 4}


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def check_password(pw: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


def make_token(user: User) -> str:
    exp = datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)
    return jwt.encode({"sub": str(user.id), "exp": exp}, JWT_SECRET, algorithm="HS256")


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE)
    if not token:
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            token = auth[7:]
    if not token:
        raise HTTPException(401, "Not signed in")
    try:
        data = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Session expired, please sign in again")
    user = db.get(User, int(data["sub"]))
    if not user or not user.active:
        raise HTTPException(401, "Account disabled")
    return user


def require(level: str):
    """Dependency factory: require at least this access level."""
    def dep(user: User = Depends(current_user)) -> User:
        if RANK.get(user.access, 0) < RANK[level]:
            raise HTTPException(403, f"Needs {level} access")
        return user
    return dep


def at_least(user: User, level: str) -> bool:
    return RANK.get(user.access, 0) >= RANK[level]


# --- a tiny in-memory login rate limiter (per IP + email) ---
_attempts: dict[str, list[float]] = {}


def login_allowed(key: str, limit: int = 8, window: int = 600) -> bool:
    now = time.time()
    hits = [t for t in _attempts.get(key, []) if now - t < window]
    _attempts[key] = hits
    return len(hits) < limit


def record_failed_login(key: str):
    _attempts.setdefault(key, []).append(time.time())
