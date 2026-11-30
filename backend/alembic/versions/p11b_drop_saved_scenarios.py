"""Phase 11: drop the retired saved_scenarios table (approved by RUT on 2026-12-01)

Revision ID: p11b_drop_saved_scenarios
Revises: p11a_eternal_corrections
Create Date: 2026-12-01

The table was used only by the retired scenario/forecasting code. Before dropping, upgrade() writes every row to
archive/retired_forecasting_20261201/data/saved_scenarios_pre_drop.json and re-reads the file to verify the row
count and primary keys; it refuses to drop if verification fails. downgrade() recreates the table and reloads the rows.
"""
import json
from pathlib import Path

from alembic import op
import sqlalchemy as sa

revision = "p11b_drop_saved_scenarios"
down_revision = "p11a_eternal_corrections"
branch_labels = None
depends_on = None

BACKUP = Path(__file__).resolve().parents[3] / "archive" / "retired_forecasting_20261201" / "data" / "saved_scenarios_pre_drop.json"
COLUMNS = ["scenario_id", "scenario_name", "company", "segment", "baseline_quarter", "forecast_horizon_quarters",
           "scenario_type", "assumptions_json", "outputs_json", "created_at", "author", "notes"]
CREATE_SQL = """CREATE TABLE saved_scenarios (
        scenario_id TEXT PRIMARY KEY,
        scenario_name TEXT NOT NULL,
        company TEXT NOT NULL,
        segment TEXT NOT NULL,
        baseline_quarter TEXT NOT NULL,
        forecast_horizon_quarters INTEGER NOT NULL,
        scenario_type TEXT NOT NULL,
        assumptions_json TEXT NOT NULL,
        outputs_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        author TEXT NOT NULL,
        notes TEXT
    )"""


def upgrade() -> None:
    conn = op.get_bind()
    exists = conn.execute(sa.text("SELECT name FROM sqlite_master WHERE type='table' AND name='saved_scenarios'")).scalar()
    if not exists:
        return
    rows = [dict(zip(COLUMNS, r)) for r in conn.execute(sa.text(f"SELECT {', '.join(COLUMNS)} FROM saved_scenarios ORDER BY scenario_id"))]
    BACKUP.parent.mkdir(parents=True, exist_ok=True)
    BACKUP.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    reread = json.loads(BACKUP.read_text(encoding="utf-8"))
    if len(reread) != len(rows) or [r["scenario_id"] for r in reread] != [r["scenario_id"] for r in rows]:
        raise RuntimeError("saved_scenarios backup verification failed; table not dropped")
    op.execute("DROP TABLE saved_scenarios")


def downgrade() -> None:
    conn = op.get_bind()
    op.execute(CREATE_SQL)
    if BACKUP.exists():
        for r in json.loads(BACKUP.read_text(encoding="utf-8")):
            conn.execute(sa.text(f"INSERT INTO saved_scenarios ({', '.join(COLUMNS)}) VALUES ({', '.join(':' + c for c in COLUMNS)})"), r)
