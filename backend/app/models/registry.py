"""
Phases 12-17 data model (2026-12-01): metric contracts and versions, structural breaks, comparability
evaluations and management commitments. Created by alembic revision p12a_research_registry.
"""
from typing import Optional
from sqlalchemy import String, Integer, Text, Float, Boolean, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from backend.app.database import Base


class MetricContract(Base):
    """One company- and segment-specific metric definition (reported or derived)."""
    __tablename__ = "metric_contracts"
    contract_id: Mapped[str] = mapped_column(String(96), primary_key=True)
    canonical_key: Mapped[str] = mapped_column(String(96), nullable=False, unique=True)
    company_id: Mapped[str] = mapped_column(String(32), ForeignKey("companies.company_id"), nullable=False, index=True)
    segment_id: Mapped[Optional[str]] = mapped_column(String(64), ForeignKey("business_segments.segment_id"), nullable=True, index=True)
    observation_metric_id: Mapped[Optional[str]] = mapped_column(String(64), ForeignKey("metric_definitions.metric_id"), nullable=True, index=True)
    metric_name: Mapped[str] = mapped_column(String(160), nullable=False)
    metric_category: Mapped[str] = mapped_column(String(48), nullable=False)
    unit: Mapped[str] = mapped_column(String(48), nullable=False)
    currency: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    numerator: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    denominator: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    formula: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    definition: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    inclusion_rules: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    exclusion_rules: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reporting_frequency: Mapped[str] = mapped_column(String(16), nullable=False, default="QUARTERLY")
    reporting_basis: Mapped[str] = mapped_column(String(32), nullable=False)  # REPORTED, DERIVED, UNVERIFIED_ESTIMATE
    source_page_id: Mapped[Optional[str]] = mapped_column(String(128), ForeignKey("source_pages.page_id"), nullable=True)
    source_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    valid_from: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    valid_to: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    definition_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # ACTIVE, DEFINITION_PARTIAL, UNVERIFIED, DISCONTINUED, RETIRED
    comparability_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    input_contracts: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON list (derived only)
    rounding_rule: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    missing_input_behaviour: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    validation_rules: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class MetricContractVersion(Base):
    __tablename__ = "metric_contract_versions"
    version_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    contract_id: Mapped[str] = mapped_column(String(96), ForeignKey("metric_contracts.contract_id"), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    valid_from: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    valid_to: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    definition: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    numerator: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    denominator: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    change_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    break_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    source_page_id: Mapped[Optional[str]] = mapped_column(String(128), ForeignKey("source_pages.page_id"), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    __table_args__ = (UniqueConstraint("contract_id", "version", name="uq_contract_version"),)


class StructuralBreak(Base):
    __tablename__ = "structural_breaks"
    break_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    company_id: Mapped[str] = mapped_column(String(32), ForeignKey("companies.company_id"), nullable=False, index=True)
    affected_segment: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    affected_contracts: Mapped[str] = mapped_column(Text, nullable=False)  # JSON list of contract_ids
    change_category: Mapped[str] = mapped_column(String(48), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    effective_period: Mapped[str] = mapped_column(String(8), nullable=False)
    announcement_period: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    previous_definition: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    new_definition: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    affected_periods: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON list
    restated: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)  # YES, NO, UNKNOWN
    evidence_page_id: Mapped[Optional[str]] = mapped_column(String(128), ForeignKey("source_pages.page_id"), nullable=True)
    evidence_excerpt: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    materiality: Mapped[str] = mapped_column(String(16), nullable=False)
    confidence: Mapped[str] = mapped_column(String(16), nullable=False)
    comparison_restrictions: Mapped[str] = mapped_column(Text, nullable=False)
    permitted_adjustments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    analyst_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False)  # SOURCE_VERIFIED, ANALYST_REVIEWED, CANDIDATE
    detection_method: Mapped[str] = mapped_column(String(32), nullable=False)  # CURATED, AUTOMATED


class ComparabilityEvaluation(Base):
    __tablename__ = "comparability_evaluations"
    evaluation_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    contract_a: Mapped[str] = mapped_column(String(96), nullable=False, index=True)
    contract_b: Mapped[str] = mapped_column(String(96), nullable=False, index=True)
    period_a: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    period_b: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    verdict: Mapped[str] = mapped_column(String(32), nullable=False)
    rule_set_version: Mapped[str] = mapped_column(String(32), nullable=False)
    result_json: Mapped[str] = mapped_column(Text, nullable=False)
    evaluated_at: Mapped[str] = mapped_column(String(32), nullable=False)


class Commitment(Base):
    __tablename__ = "commitments"
    commitment_id: Mapped[str] = mapped_column(String(48), primary_key=True)
    company_id: Mapped[str] = mapped_column(String(32), ForeignKey("companies.company_id"), nullable=False, index=True)
    business_segment: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    commitment_title: Mapped[str] = mapped_column(String(255), nullable=False)
    original_statement: Mapped[str] = mapped_column(Text, nullable=False)
    commitment_type: Mapped[str] = mapped_column(String(16), nullable=False)  # QUANTITATIVE, QUALITATIVE
    target_contract_id: Mapped[Optional[str]] = mapped_column(String(96), nullable=True)
    target_metric: Mapped[Optional[str]] = mapped_column(String(96), nullable=True)
    baseline_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    target_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    target_unit: Mapped[Optional[str]] = mapped_column(String(48), nullable=True)
    announcement_period: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    target_deadline: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    source_document_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    source_document_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    source_page_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    physical_pdf_page: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    evidence_excerpt: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evaluation_period: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    actual_result: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    actual_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    actual_observation_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    actual_source_page_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    evaluation_status: Mapped[str] = mapped_column(String(32), nullable=False)
    evaluation_method: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evaluation_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(String(48), nullable=False)
    legacy_ids: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
