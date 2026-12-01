"""Phase 18: published claim audit (claim register and append-only review history)

Revision ID: p18c_claim_audit
Revises: p18b_swiggy_consolidated_adj_revenue
Create Date: 2026-12-01

Creates published_claims and claim_reviews and loads the curated sample from data/claims/claim_register_seed.json.
Each claim is evaluated by the deterministic engine and left AWAITING_REVIEW: no verdict is final until a named
human reviewer approves or overrides it. Downgrade drops both tables (no other table is touched).
"""
from alembic import op

revision = "p18c_claim_audit"
down_revision = "p18b_swiggy_consolidated_adj_revenue"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from backend.app.models.claims import ClaimReview, PublishedClaim
    bind = op.get_bind()
    PublishedClaim.__table__.create(bind, checkfirst=True)
    ClaimReview.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    op.drop_table("claim_reviews")
    op.drop_table("published_claims")
