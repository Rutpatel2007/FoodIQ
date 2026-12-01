"""Configuration validation at startup. In production FoodIQ refuses to start with an unsafe or incomplete setup."""
import logging
import os
import sqlite3
from typing import List

from backend.app.analytics.repository import _get_sqlite_path

log = logging.getLogger("foodiq.startup")
ENVIRONMENTS = ("development", "test", "production")


def environment() -> str:
    return os.getenv("FOODIQ_ENV", "development").lower()


def migration_head() -> str:
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from backend.app.config import settings
    cfg = Config(str(settings.BASE_DIR / "backend" / "alembic.ini"))
    cfg.set_main_option("script_location", str(settings.BASE_DIR / "backend" / "alembic"))
    return ScriptDirectory.from_config(cfg).get_current_head()


def problems() -> List[str]:
    from backend.app.config import settings
    out = []
    env = environment()
    if env not in ENVIRONMENTS:
        out.append(f"FOODIQ_ENV must be one of {ENVIRONMENTS}")
    path = _get_sqlite_path()
    if not os.path.exists(path):
        out.append("database file not found (set DATABASE_URL or build the database)")
        return out
    with sqlite3.connect(path) as c:
        try:
            rev = c.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        except sqlite3.Error:
            rev = None
        if rev != migration_head():
            out.append(f"database schema {rev} is not at migration head {migration_head()} (run alembic upgrade head)")
        try:
            if not c.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND is_active=1").fetchone()[0]:
                out.append("no active administrator (python -m backend.app.security.cli create-admin)")
        except sqlite3.Error:
            out.append("users table missing (run alembic upgrade head)")
    if not settings.SWIGGY_PACK_DIR.exists() or not settings.ETERNAL_PACK_DIR.exists():
        out.append("source-document archive not found (evidence pages and PDFs will be unavailable)")
    if env == "production":
        if os.getenv("FOODIQ_COOKIE_SECURE", "false").lower() != "true":
            out.append("FOODIQ_COOKIE_SECURE must be true in production (serve over HTTPS)")
        if os.getenv("FOODIQ_DOCS_PUBLIC", "false").lower() == "true":
            out.append("FOODIQ_DOCS_PUBLIC must not be true in production")
    return out


def check_or_exit() -> List[str]:
    found = problems()
    for p in found:
        log.warning("configuration: %s", p)
    if environment() == "production" and found:
        raise RuntimeError("FoodIQ will not start in production: " + "; ".join(found))
    return found
