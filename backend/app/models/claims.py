"""
Phase 18 data model (Published Claim Audit, 2026-12-01). Created by alembic revision p18c_claim_audit.

published_claims holds each claim with its exact wording, the structured checks an analyst extracted from it, the
engine's proposed verdict and the reviewed final verdict. claim_reviews is the append-only audit history: every
system evaluation and every human decision is a row, never an update.
"""
from typing import Optional

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database import Base


class PublishedClaim(Base):
    __tablename__ = "published_claims"
    claim_id: Mapped[str] = mapped_column(String(48), primary_key=True)
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)  # exact published wording, never edited
    claim_source: Mapped[str] = mapped_column(Text, nullable=False)
    claim_source_type: Mapped[str] = mapped_column(String(32), nullable=False)  # COMPANY_DISCLOSURE, FOODIQ_REPORT, THIRD_PARTY, ANALYST_ENTRY
    claim_source_ref: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    claim_author: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    publication_date: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    company: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # ETERNAL, SWIGGY, BOTH
    segment: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    metric: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reporting_period: Mapped[Optional[str]] = mapped_column(String(48), nullable=True)
    claim_type: Mapped[str] = mapped_column(String(24), nullable=False)  # NUMERICAL, COMPARATIVE, CAUSAL, QUALITATIVE, ACCOUNTING
    extracted_values: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    expected_definition: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    checks_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON list of structured checks
    source_references: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON list of page ids
    evaluation_method: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    proposed_verdict: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    proposed_rationale: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evaluation_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evaluated_at: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    engine_version: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    final_verdict: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    correction: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewer_status: Mapped[str] = mapped_column(String(24), nullable=False, default="AWAITING_REVIEW")
    limitations: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(String(96), nullable=True)
    created_at: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)


class ClaimReview(Base):
    __tablename__ = "claim_reviews"
    review_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    claim_id: Mapped[str] = mapped_column(String(48), ForeignKey("published_claims.claim_id"), nullable=False, index=True)
    actor: Mapped[str] = mapped_column(String(96), nullable=False)
    actor_type: Mapped[str] = mapped_column(String(16), nullable=False)  # SYSTEM or HUMAN
    action: Mapped[str] = mapped_column(String(32), nullable=False)  # SYSTEM_EVALUATION, APPROVE, OVERRIDE, RETURN_FOR_EVIDENCE, REOPEN
    previous_status: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    new_status: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    proposed_verdict: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    final_verdict: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    changes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evidence_refs: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)
