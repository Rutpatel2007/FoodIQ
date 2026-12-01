"""Phase 19: stored research reports with versions, data snapshot fingerprint and validation (alembic p19a)."""
from typing import Optional

from sqlalchemy import Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database import Base


class ResearchReport(Base):
    __tablename__ = "research_reports"
    report_id: Mapped[str] = mapped_column(String(48), primary_key=True)
    family_id: Mapped[str] = mapped_column(String(48), nullable=False, index=True)  # same type + parameters
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    supersedes: Mapped[Optional[str]] = mapped_column(String(48), nullable=True)
    report_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    params_json: Mapped[str] = mapped_column(Text, nullable=False)
    actor: Mapped[str] = mapped_column(String(96), nullable=False)
    generated_at: Mapped[str] = mapped_column(String(32), nullable=False)
    data_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    rule_set_version: Mapped[str] = mapped_column(String(32), nullable=False)
    calc_version: Mapped[str] = mapped_column(String(32), nullable=False)
    template_version: Mapped[str] = mapped_column(String(32), nullable=False)
    validation_status: Mapped[str] = mapped_column(String(24), nullable=False)
    validation_json: Mapped[str] = mapped_column(Text, nullable=False)
    document_json: Mapped[str] = mapped_column(Text, nullable=False)
    files_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
