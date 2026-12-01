import os
import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Add project root to sys.path
BASE_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(BASE_DIR))

if os.getenv("FOODIQ_ENV", "").lower() == "production":
    raise SystemExit("Refusing to run tests with FOODIQ_ENV=production: tests write to the database.")

from backend.app.database import Base, get_db
from backend.app.main import app

# ---------------------------------------------------------------- authentication for tests (2026-12-02)
# Every API route now requires a signed-in user. Tests run as a dedicated administrator created in the test
# database copy; TestClient instances get its session cookie and the CSRF header unless created with anonymous=True.
import secrets as _secrets
from starlette.testclient import TestClient as _StarletteTestClient
from backend.app.security import auth as _auth

_TEST_USER = "test-admin"


def _test_session_token() -> str:
    from alembic import command
    from alembic.config import Config
    cfg = Config(str(BASE_DIR / "backend" / "alembic.ini"))
    cfg.set_main_option("script_location", str(BASE_DIR / "backend" / "alembic"))
    command.upgrade(cfg, "head")
    if not _auth.get_user(_TEST_USER):
        _auth.create_user(_TEST_USER, "Test Administrator", "admin", "Test-" + _secrets.token_hex(8) + "aA1", actor="pytest")
    import hashlib, sqlite3
    from datetime import datetime, timedelta, timezone
    token = _secrets.token_urlsafe(32)
    with sqlite3.connect(_auth._get_sqlite_path()) as c:
        now = datetime.now(timezone.utc)
        c.execute("INSERT INTO sessions (token_hash, username, created_at, expires_at, last_seen_at, ip) VALUES (?,?,?,?,?,?)",
                  (hashlib.sha256(token.encode()).hexdigest(), _TEST_USER, now.isoformat(), (now + timedelta(hours=6)).isoformat(), now.isoformat(), "pytest"))
    return token


TEST_TOKEN = _test_session_token()
_orig_init = _StarletteTestClient.__init__


def _authed_init(self, *args, anonymous: bool = False, **kwargs):
    _orig_init(self, *args, **kwargs)
    if not anonymous:
        self.cookies.set(_auth.COOKIE, TEST_TOKEN)
        self.headers[_auth.CSRF_HEADER] = "1"


_StarletteTestClient.__init__ = _authed_init
from backend.app.config import settings
from backend.app.ingestion.runner import run_full_ingestion

@pytest.fixture(scope="session")
def test_db_session():
    """Provides a database session with full ingested data."""
    # Run ingestion on the database to ensure populated data
    run_full_ingestion()
    from backend.app.database import SessionLocal
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@pytest.fixture(scope="session")
def client():
    """Provides a FastAPI TestClient."""
    return TestClient(app)
