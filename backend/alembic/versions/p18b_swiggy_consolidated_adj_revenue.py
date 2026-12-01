"""Milestone 1: add Swiggy consolidated Adjusted Revenue printed in the letters (Q1FY26-Q2FY27)

Revision ID: p18b_swiggy_consolidated_adj_revenue
Revises: p18a_milestone1_integrity
Create Date: 2026-12-01

Inserts six REPORTED observations from data/source_evidence/swiggy_added_observations.csv. Each value is printed in
the quarter's highlights and equals the sum of the five segment adjusted revenues (within INR 1 crore). FY25 quarters
are not printed and are not derived. Downgrade deletes exactly these six rows.
"""
from alembic import op

revision = "p18b_swiggy_consolidated_adj_revenue"
down_revision = "p18a_milestone1_integrity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from backend.app.registry.registers import add_swiggy_observations
    from backend.app.registry.seed import seed_all
    conn = op.get_bind()
    add_swiggy_observations(conn)
    seed_all(conn.connection.dbapi_connection if hasattr(conn.connection, "dbapi_connection") else conn.connection)


def downgrade() -> None:
    from backend.app.registry.registers import remove_swiggy_observations
    remove_swiggy_observations(op.get_bind())
