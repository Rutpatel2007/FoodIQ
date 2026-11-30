"""Phase 11: apply Eternal canonical-data corrections from the source reconciliation register

Revision ID: p11a_eternal_corrections
Revises: 35e4bafc2e8f
Create Date: 2026-12-01

Data-only migration. Reads data/source_evidence/eternal_correction_register.csv and, for each row:
* checks the observation still holds the original value/page (refuses to run otherwise);
* updates value, verified_value, source document/page and observation type as registered;
* keeps raw_source_value unchanged (original extraction evidence is never overwritten);
* appends a dated note to analyst_notes;
* writes one data_quality_flags row (flag_id 'DQ-<correction_id>') whose audit_trail stores the full register row
  plus the previous analyst_notes, so downgrade() can restore the exact prior state.
"""
import csv
import json
from datetime import datetime
from pathlib import Path

from alembic import op
import sqlalchemy as sa

revision = "p11a_eternal_corrections"
down_revision = "35e4bafc2e8f"
branch_labels = None
depends_on = None

REGISTER = Path(__file__).resolve().parents[3] / "data" / "source_evidence" / "eternal_correction_register.csv"


def _rows():
    with open(REGISTER, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def upgrade() -> None:
    conn = op.get_bind()
    rows = _rows()
    # Safety: every observation must still be in its original state
    for r in rows:
        cur = conn.execute(
            sa.text("SELECT value, source_page_id, analyst_notes FROM metric_observations WHERE observation_id=:o"),
            {"o": r["observation_id"]},
        ).fetchone()
        if cur is None:
            raise RuntimeError(f"{r['correction_id']}: observation {r['observation_id']} not found")
        if abs(float(cur[0]) - float(r["original_value"])) > 0.005 or cur[1] != r["original_source_page_id"]:
            raise RuntimeError(f"{r['correction_id']}: observation is not in its registered original state; aborting")

    now = datetime.utcnow().isoformat(timespec="seconds")
    for r in rows:
        prev_notes = conn.execute(
            sa.text("SELECT analyst_notes FROM metric_observations WHERE observation_id=:o"), {"o": r["observation_id"]}
        ).scalar()
        value_changed = "VALUE" in r["correction_type"]
        note = (
            f" [{r['correction_id']} 2026-12-01: {r['correction_type']} correction. "
            + (f"Value {float(r['original_value']):g} -> {float(r['corrected_value']):g}. " if value_changed else "")
            + f"Evidence: {r['evidence_document_id']} PDF p.{r['evidence_pdf_page']} ({r['evidence_type'].split(' ')[0]}). "
            + "Original preserved in data_quality_flags and data/source_evidence/eternal_correction_register.csv.]"
        )
        conn.execute(
            sa.text(
                "UPDATE metric_observations SET value=:v, verified_value=:v, source_document_id=:d, source_page_id=:p, "
                "observation_type=:t, validation_status=CASE WHEN :vc THEN 'CORRECTED' ELSE validation_status END, "
                "analyst_notes=COALESCE(analyst_notes,'') || :n WHERE observation_id=:o"
            ),
            {"v": float(r["corrected_value"]), "d": r["corrected_source_document_id"], "p": r["corrected_source_page_id"],
             "t": r["corrected_observation_type"], "vc": 1 if value_changed else 0, "n": note, "o": r["observation_id"]},
        )
        audit = dict(r)
        audit["previous_analyst_notes"] = prev_notes
        audit["previous_validation_status_rule"] = "set to CORRECTED only for VALUE corrections"
        conn.execute(
            sa.text(
                "INSERT INTO data_quality_flags (flag_id, observation_id, issue_code, severity, issue_description, audit_trail, is_resolved, created_at) "
                "VALUES (:f, :o, :c, :s, :d, :a, 1, :t)"
            ),
            {"f": f"DQ-{r['correction_id']}", "o": r["observation_id"],
             "c": "CANONICAL_VALUE_CORRECTED" if value_changed else "SOURCE_LINEAGE_CORRECTED",
             "s": "HIGH" if value_changed else "MEDIUM",
             "d": (f"{r['metric_id']} {r['quarter']}: {float(r['original_value']):g} -> {float(r['corrected_value']):g}; " if value_changed else f"{r['metric_id']} {r['quarter']}: ")
                  + r["reason"],
             "a": json.dumps(audit, ensure_ascii=False), "t": now},
        )


def downgrade() -> None:
    conn = op.get_bind()
    for r in _rows():
        flag = conn.execute(sa.text("SELECT audit_trail FROM data_quality_flags WHERE flag_id=:f"), {"f": f"DQ-{r['correction_id']}"}).scalar()
        prev_notes = json.loads(flag)["previous_analyst_notes"] if flag else None
        prev_status = "RESTATED" if r["original_observation_type"] == "OCR_VERIFIED" else "PASSED"
        conn.execute(
            sa.text(
                "UPDATE metric_observations SET value=:v, verified_value=:v, source_document_id=:d, source_page_id=:p, "
                "observation_type=:t, validation_status=CASE WHEN validation_status='CORRECTED' THEN :ps ELSE validation_status END, "
                "analyst_notes=:n WHERE observation_id=:o"
            ),
            {"v": float(r["original_value"]), "d": r["original_source_document_id"], "p": r["original_source_page_id"],
             "t": r["original_observation_type"], "ps": prev_status, "n": prev_notes, "o": r["observation_id"]},
        )
        conn.execute(sa.text("DELETE FROM data_quality_flags WHERE flag_id=:f"), {"f": f"DQ-{r['correction_id']}"})
