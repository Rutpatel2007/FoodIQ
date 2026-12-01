"""
FoodIQ backup, verification and restore test (Productisation 5.4).

  python scripts/ops/backup.py backup            # online backup of the database (SQLite backup API) + manifest
  python scripts/ops/backup.py verify FILE       # integrity, schema revision and row counts against the manifest
  python scripts/ops/backup.py restore-test FILE # restore into a scratch file, verify it and open the app's checks on it
  python scripts/ops/backup.py archive-manifest  # SHA-256 list of the source PDFs (they never change; back them up once)

Backups go to FOODIQ_BACKUP_DIR (default data/backups). The live database is never modified by this script.
Restore (manual, documented in docs/OPERATIONS.md): stop the app, copy the verified backup over the database file,
run `alembic upgrade head`, start the app.
"""
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.app.analytics.repository import _get_sqlite_path  # noqa: E402

KEY_TABLES = ["metric_observations", "source_documents", "source_pages", "metric_contracts", "structural_breaks", "commitments",
              "published_claims", "claim_reviews", "research_reports", "data_quality_flags", "users", "audit_events"]


def _sha(fp: Path) -> str:
    h = hashlib.sha256()
    with open(fp, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _facts(db: Path) -> dict:
    with closing(sqlite3.connect(db)) as c:
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        return {"integrity": c.execute("PRAGMA integrity_check").fetchone()[0],
                "schema_revision": c.execute("SELECT version_num FROM alembic_version").fetchone()[0] if "alembic_version" in tables else None,
                "row_counts": {t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in KEY_TABLES if t in tables}}


def backup() -> Path:
    src = Path(_get_sqlite_path())
    out_dir = Path(os.getenv("FOODIQ_BACKUP_DIR", ROOT / "data" / "backups"))
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = out_dir / f"foodiq-{stamp}.db"
    with closing(sqlite3.connect(src)) as s, closing(sqlite3.connect(dest)) as d:
        s.backup(d)  # consistent online copy, safe while the app is running
    manifest = {"backup": dest.name, "created_at": stamp, "source": "database", "sha256": _sha(dest), **_facts(dest)}
    (out_dir / f"foodiq-{stamp}.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(json.dumps(manifest, indent=1))
    return dest


def verify(fp: Path) -> dict:
    manifest = json.loads(fp.with_suffix(".json").read_text(encoding="utf-8"))
    facts = _facts(fp)
    ok = (_sha(fp) == manifest["sha256"] and facts["integrity"] == "ok" and facts["schema_revision"] == manifest["schema_revision"]
          and facts["row_counts"] == manifest["row_counts"])
    return {"backup": fp.name, "verified": ok, "checksum_matches": _sha(fp) == manifest["sha256"], **facts}


def restore_test(fp: Path) -> dict:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        target = Path(tmp) / "restored.db"
        shutil.copyfile(fp, target)
        facts = _facts(target)
        manifest = json.loads(fp.with_suffix(".json").read_text(encoding="utf-8"))
        os.environ["DATABASE_URL"] = f"sqlite:///{target.as_posix()}"
        from backend.app.security.startup import problems
        from backend.app.registry.services import evidence_coverage
        app_problems = [p for p in problems() if "administrator" not in p and "archive" not in p]
        cov = evidence_coverage(str(target))
        result = {"backup": fp.name, "restored_to": "temporary file", "integrity": facts["integrity"],
                  "row_counts_match_manifest": facts["row_counts"] == manifest["row_counts"],
                  "schema_revision": facts["schema_revision"], "app_checks": app_problems or "OK",
                  "observations_readable": cov["observations"], "passed": facts["integrity"] == "ok"
                  and facts["row_counts"] == manifest["row_counts"] and not app_problems and cov["observations"] > 0}
    print(json.dumps(result, indent=1))
    return result


def archive_manifest() -> None:
    from backend.app.config import settings
    rows = []
    for d in (settings.ETERNAL_PACK_DIR / "PDFs", settings.SWIGGY_PACK_DIR / "PDFs"):
        for f in sorted(d.glob("*.pdf")):
            rows.append({"file": f"{d.parent.name}/PDFs/{f.name}", "bytes": f.stat().st_size, "sha256": _sha(f)})
    out = ROOT / "data" / "backups" / "source_archive_manifest.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(f"{len(rows)} source PDFs listed in {out.relative_to(ROOT)}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "backup"
    if cmd == "backup":
        backup()
    elif cmd == "verify":
        print(json.dumps(verify(Path(sys.argv[2])), indent=1))
    elif cmd == "restore-test":
        sys.exit(0 if restore_test(Path(sys.argv[2]))["passed"] else 1)
    elif cmd == "archive-manifest":
        archive_manifest()
    else:
        print(__doc__)
        sys.exit(2)
