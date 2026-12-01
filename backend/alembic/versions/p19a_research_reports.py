"""Phase 19: research_reports (versioned, validated, fingerprinted report store)

Revision ID: p19a_research_reports
Revises: p18c_claim_audit
Create Date: 2026-12-01

Adds one table. The legacy generated_reports table is left untouched. Downgrade drops research_reports only.
"""
from alembic import op

revision = "p19a_research_reports"
down_revision = "p18c_claim_audit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from backend.app.models.research_reports import ResearchReport
    ResearchReport.__table__.create(op.get_bind(), checkfirst=True)


def downgrade() -> None:
    op.drop_table("research_reports")
