"""
Productisation 3: local accounts, sessions, roles and the append-only audit log.

* Passwords: scrypt (n=2**14, r=8, p=1) with a 16-byte random salt; never stored or logged in plain text.
* Sessions: 32-byte random token in an HttpOnly, SameSite=Strict cookie; only its SHA-256 is stored; expires after
  FOODIQ_SESSION_HOURS (default 12) and on logout.
* Brute force: 5 failed logins lock the account for 15 minutes (failures are counted even for unknown names, without
  revealing which names exist).
* Roles (ordered): viewer < analyst < reviewer < admin.
* Audit: audit_events is append-only through this module; no API edits or deletes it.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from backend.app.analytics.repository import _get_sqlite_path

ROLES = ["viewer", "analyst", "reviewer", "admin"]
COOKIE = "foodiq_session"
CSRF_HEADER = "x-foodiq-csrf"
MAX_FAILED = 5
LOCK_MINUTES = 15
USERNAME = re.compile(r"^[a-z0-9._-]{3,40}$")


class AuthError(ValueError):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(d: datetime) -> str:
    return d.isoformat(timespec="seconds")


def _conn(db_path: Optional[str] = None) -> sqlite3.Connection:
    c = sqlite3.connect(_get_sqlite_path(db_path))
    c.row_factory = sqlite3.Row
    return c


def session_hours() -> int:
    return int(os.getenv("FOODIQ_SESSION_HOURS", "12"))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return f"scrypt$16384$8$1${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, dk = stored.split("$")
        got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=len(bytes.fromhex(dk)))
        return hmac.compare_digest(got, bytes.fromhex(dk))
    except Exception:
        return False


def check_password_policy(password: str) -> None:
    if len(password or "") < 12:
        raise AuthError("Password must be at least 12 characters")
    if password.lower() == password or password.upper() == password or not re.search(r"\d", password):
        raise AuthError("Password must mix upper- and lower-case letters and include a digit")


def audit(actor: str, action: str, target: Optional[str] = None, before: Any = None, after: Any = None,
          detail: Optional[str] = None, ip: Optional[str] = None, db_path: Optional[str] = None) -> None:
    with _conn(db_path) as c:
        c.execute("INSERT INTO audit_events (event_id, occurred_at, actor, action, target, before_json, after_json, detail, ip) "
                  "VALUES (?,?,?,?,?,?,?,?,?)",
                  (f"AE-{uuid.uuid4().hex[:16]}", _iso(_now()), actor, action, target,
                   json.dumps(before, default=str) if before is not None else None,
                   json.dumps(after, default=str) if after is not None else None, detail, ip))


def list_audit(limit: int = 200, action: Optional[str] = None, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    sql, args = "SELECT * FROM audit_events", []
    if action:
        sql += " WHERE action=?"
        args.append(action)
    with _conn(db_path) as c:
        return [dict(r) for r in c.execute(sql + " ORDER BY occurred_at DESC, rowid DESC LIMIT ?", args + [min(limit, 1000)])]


# ---------------------------------------------------------------- users
def create_user(username: str, display_name: str, role: str, password: str, actor: str = "system", db_path: Optional[str] = None) -> Dict[str, Any]:
    username = (username or "").strip().lower()
    if not USERNAME.match(username):
        raise AuthError("Username: 3-40 characters, lower-case letters, digits, dot, dash or underscore")
    if role not in ROLES:
        raise AuthError(f"Role must be one of {ROLES}")
    check_password_policy(password)
    with _conn(db_path) as c:
        if c.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            raise AuthError("Username already exists")
        c.execute("INSERT INTO users (username, display_name, role, password_hash, is_active, failed_logins, locked_until, created_at, password_changed_at) "
                  "VALUES (?,?,?,?,1,0,NULL,?,?)", (username, display_name.strip() or username, role, hash_password(password), _iso(_now()), _iso(_now())))
    audit(actor, "USER_CREATED", username, after={"role": role, "display_name": display_name}, db_path=db_path)
    return get_user(username, db_path)


def get_user(username: str, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    with _conn(db_path) as c:
        r = c.execute("SELECT username, display_name, role, is_active, created_at, password_changed_at, locked_until FROM users WHERE username=?",
                      (username,)).fetchone()
    return dict(r) if r else None


def list_users(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    with _conn(db_path) as c:
        return [dict(r) for r in c.execute("SELECT username, display_name, role, is_active, created_at, password_changed_at, locked_until FROM users ORDER BY username")]


def update_user(username: str, actor: str, role: Optional[str] = None, is_active: Optional[bool] = None,
                password: Optional[str] = None, db_path: Optional[str] = None) -> Dict[str, Any]:
    before = get_user(username, db_path)
    if not before:
        raise AuthError("Unknown user")
    if role is not None and role not in ROLES:
        raise AuthError(f"Role must be one of {ROLES}")
    if username == actor and ((role is not None and role != "admin") or is_active is False):
        raise AuthError("Administrators cannot demote or disable their own account")
    with _conn(db_path) as c:
        if role is not None:
            c.execute("UPDATE users SET role=? WHERE username=?", (role, username))
        if is_active is not None:
            c.execute("UPDATE users SET is_active=? WHERE username=?", (1 if is_active else 0, username))
            if not is_active:
                c.execute("DELETE FROM sessions WHERE username=?", (username,))
        if password is not None:
            check_password_policy(password)
            c.execute("UPDATE users SET password_hash=?, password_changed_at=?, failed_logins=0, locked_until=NULL WHERE username=?",
                      (hash_password(password), _iso(_now()), username))
            c.execute("DELETE FROM sessions WHERE username=?", (username,))
    after = get_user(username, db_path)
    audit(actor, "USER_UPDATED", username, before={k: before[k] for k in ("role", "is_active")},
          after={k: after[k] for k in ("role", "is_active")}, detail="password reset" if password else None, db_path=db_path)
    return after


# ---------------------------------------------------------------- sessions
def login(username: str, password: str, ip: Optional[str] = None, db_path: Optional[str] = None) -> Dict[str, Any]:
    username = (username or "").strip().lower()
    now = _now()
    outcome, token = None, None
    with _conn(db_path) as c:  # decide and update in one transaction; audit after it commits
        u = c.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if u and u["locked_until"] and datetime.fromisoformat(u["locked_until"]) > now:
            outcome = "LOCKED"
        elif not (u and u["is_active"] and verify_password(password or "", u["password_hash"])):
            outcome = "FAILED"
            if u:
                fails = (u["failed_logins"] or 0) + 1
                lock = _iso(now + timedelta(minutes=LOCK_MINUTES)) if fails >= MAX_FAILED else None
                c.execute("UPDATE users SET failed_logins=?, locked_until=? WHERE username=?", (0 if lock else fails, lock, username))
        else:
            outcome, token = "OK", secrets.token_urlsafe(32)
            c.execute("UPDATE users SET failed_logins=0, locked_until=NULL WHERE username=?", (username,))
            c.execute("INSERT INTO sessions (token_hash, username, created_at, expires_at, last_seen_at, ip) VALUES (?,?,?,?,?,?)",
                      (hashlib.sha256(token.encode()).hexdigest(), username, _iso(now), _iso(now + timedelta(hours=session_hours())), _iso(now), ip))
    if outcome == "LOCKED":
        audit(username, "LOGIN_BLOCKED_LOCKED", username, ip=ip, db_path=db_path)
        raise AuthError("Too many failed attempts; try again later")
    if outcome == "FAILED":
        audit(username or "?", "LOGIN_FAILED", username, ip=ip, db_path=db_path)
        raise AuthError("Invalid username or password")
    audit(username, "LOGIN", username, ip=ip, db_path=db_path)
    return {"token": token, "user": get_user(username, db_path)}


def session_user(token: Optional[str], db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    if not token:
        return None
    th = hashlib.sha256(token.encode()).hexdigest()
    with _conn(db_path) as c:
        r = c.execute("SELECT s.expires_at, u.username, u.display_name, u.role, u.is_active FROM sessions s JOIN users u ON u.username=s.username "
                      "WHERE s.token_hash=?", (th,)).fetchone()
        if not r or not r["is_active"] or datetime.fromisoformat(r["expires_at"]) <= _now():
            if r:
                c.execute("DELETE FROM sessions WHERE token_hash=?", (th,))
            return None
        c.execute("UPDATE sessions SET last_seen_at=? WHERE token_hash=?", (_iso(_now()), th))
    return {"username": r["username"], "display_name": r["display_name"], "role": r["role"]}


def logout(token: Optional[str], db_path: Optional[str] = None) -> None:
    u = session_user(token, db_path)
    if token:
        with _conn(db_path) as c:
            c.execute("DELETE FROM sessions WHERE token_hash=?", (hashlib.sha256(token.encode()).hexdigest(),))
    if u:
        audit(u["username"], "LOGOUT", u["username"], db_path=db_path)


def has_role(user: Optional[Dict[str, Any]], role: str) -> bool:
    return bool(user) and ROLES.index(user["role"]) >= ROLES.index(role)


def admin_count(db_path: Optional[str] = None) -> int:
    with _conn(db_path) as c:
        return c.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND is_active=1").fetchone()[0]
