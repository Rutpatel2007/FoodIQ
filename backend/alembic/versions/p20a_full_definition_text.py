"""Data fix: restore Swiggy metric definitions that ingestion cut at 128 characters

Revision ID: p20a_full_definition_text
Revises: p19a_research_reports
Create Date: 2026-12-01

Found while building the Phase 20 assistant benchmark: 19+ Swiggy definitions in metric_definitions.native_term
ended mid-word (e.g. "...excludes Platf"). This restores the full company definition from the research pack's
metric_definitions.csv, but only where the stored text is exactly the first 128 characters of the source text.
Downgrade re-applies the 128-character cut to the same rows. The registry is re-seeded so contracts carry the text.
"""
import csv

import sqlalchemy as sa
from alembic import op

revision = "p20a_full_definition_text"
down_revision = "p19a_research_reports"
branch_labels = None
depends_on = None


def _source_rows():
    from backend.app.config import settings
    fp = settings.SWIGGY_PACK_DIR / "FoodIQ_Swiggy_Research_Pack" / "data" / "curated" / "metric_definitions.csv"
    with open(fp, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _pairs(conn):
    for r in _source_rows():
        full = (r.get("company_definition") or "").strip()
        if len(full) <= 128:
            continue
        for mid, cur in conn.execute(sa.text("SELECT metric_id, native_term FROM metric_definitions WHERE company_id='SWIGGY'")).fetchall():
            if cur == full[:128]:
                yield mid, full


def _reseed(conn):
    from backend.app.registry.seed import seed_all
    seed_all(conn.connection.dbapi_connection if hasattr(conn.connection, "dbapi_connection") else conn.connection)


def upgrade() -> None:
    conn = op.get_bind()
    for mid, full in list(_pairs(conn)):
        conn.execute(sa.text("UPDATE metric_definitions SET native_term=:t WHERE metric_id=:m"), {"t": full, "m": mid})
    _reseed(conn)


def downgrade() -> None:
    conn = op.get_bind()
    full_texts = {(r.get("company_definition") or "").strip() for r in _source_rows()}
    for mid, cur in conn.execute(sa.text("SELECT metric_id, native_term FROM metric_definitions WHERE company_id='SWIGGY'")).fetchall():
        if cur in full_texts and len(cur) > 128:
            conn.execute(sa.text("UPDATE metric_definitions SET native_term=:t WHERE metric_id=:m"), {"t": cur[:128], "m": mid})
    _reseed(conn)
