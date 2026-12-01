"""Phases 12-17: metric contracts, versions, structural breaks, comparability evaluations, commitments

Revision ID: p12a_research_registry
Revises: p11c_comparability_rules
Create Date: 2026-12-01

Creates five new tables (no existing table is altered) and seeds them from the curated, source-cited specs in
backend/app/registry/. downgrade() drops only these five tables.
"""
from alembic import op

revision = "p12a_research_registry"
down_revision = "p11c_comparability_rules"
branch_labels = None
depends_on = None

TABLES = ["metric_contract_versions", "comparability_evaluations", "commitments", "structural_breaks", "metric_contracts"]


def upgrade() -> None:
    from backend.app.database import Base
    import backend.app.models  # noqa: F401  (registers all ORM tables)
    from backend.app.registry.seed import seed_all
    conn = op.get_bind()
    meta_tables = [Base.metadata.tables[t] for t in ["metric_contracts", "metric_contract_versions", "structural_breaks",
                                                      "comparability_evaluations", "commitments"]]
    Base.metadata.create_all(bind=conn, tables=meta_tables)
    seed_all(conn.connection.dbapi_connection if hasattr(conn.connection, "dbapi_connection") else conn.connection)


def downgrade() -> None:
    for t in TABLES:
        op.execute(f"DROP TABLE IF EXISTS {t}")
