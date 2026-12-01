"""
Operational commands (used by the container entrypoint and documented in docs/OPERATIONS.md).

  python -m backend.app.maintenance bootstrap   # build a database from the source archive when none exists, stamp schema head
  python -m backend.app.maintenance upgrade     # apply migrations, rebuild derived tables
  python -m backend.app.maintenance check       # configuration problems (exit 1 if any)
"""
import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config

from backend.app.analytics.repository import _get_sqlite_path
from backend.app.config import settings


def _alembic() -> Config:
    cfg = Config(str(settings.BASE_DIR / "backend" / "alembic.ini"))
    cfg.set_main_option("script_location", str(settings.BASE_DIR / "backend" / "alembic"))
    return cfg


def bootstrap() -> int:
    path = Path(_get_sqlite_path())
    if path.exists() and path.stat().st_size > 0:
        print(f"database exists ({path.name}); nothing to bootstrap")
        return 0
    if not (settings.SWIGGY_PACK_DIR.exists() and settings.ETERNAL_PACK_DIR.exists()):
        print("source archive not found: mount the FoodIQ_Eternal_Compact and FoodIQ_Swiggy_Compact packs", file=sys.stderr)
        return 2
    from backend.app.ingestion.runner import run_full_ingestion
    run_full_ingestion()  # creates every table, ingests, replays registers, seeds registry and claims, rebuilds derived tables
    command.stamp(_alembic(), "head")
    print("database built from the source archive and stamped at schema head")
    return 0


def upgrade() -> int:
    command.upgrade(_alembic(), "head")
    from backend.app.analytics.repository import build_and_materialize_analytical_tables
    build_and_materialize_analytical_tables()
    print("schema at head; derived tables rebuilt")
    return 0


def check() -> int:
    from backend.app.security.startup import problems
    found = problems()
    print("\n".join(found) if found else "configuration OK")
    return 1 if found else 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    fn = {"bootstrap": bootstrap, "upgrade": upgrade, "check": check}.get(cmd)
    if not fn:
        print(__doc__)
        sys.exit(2)
    sys.exit(fn())
