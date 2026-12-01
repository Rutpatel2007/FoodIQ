"""Milestone 1 (pre-launch audit): Swiggy lineage corrections, source-conflict resolutions, reviewed break candidates

Revision ID: p18a_milestone1_integrity
Revises: p12a_research_registry
Create Date: 2026-12-01

* Adds resolution columns to source_conflicts and fills them from data/source_evidence/source_conflict_resolutions.csv.
* Applies data/source_evidence/swiggy_correction_register.csv (lineage and observation-type corrections only; no value
  changes). Refuses to run if any observation is not in its registered original state. Each change writes a
  data_quality_flags row holding the previous state, so downgrade() restores it exactly.
* Reviews RULE-QCOMM-NOV: ADJUSTED (with no real adjustment) -> DIRECTIONAL.
* Re-seeds the registry tables (contracts, breaks with candidate reviews, commitments) from the curated specs.

Recovery: data/foodiq.db was copied to archive/phase11_pre_correction_20261201/foodiq_pre_p18a.db before upgrade.
"""
from alembic import op
import sqlalchemy as sa

revision = "p18a_milestone1_integrity"
down_revision = "p12a_research_registry"
branch_labels = None
depends_on = None

NEW_COLS = [("affected_observation_ids", sa.Text()), ("resolution_status", sa.String(48)),
            ("resolution_rationale", sa.Text()), ("reviewed_on", sa.String(16))]


RULE_ID = "RULE-QCOMM-NOV"
RULE_ORIGINAL = dict(t="ADJUSTED", a="swiggy_nov_cr vs eternal_qcomm_nov", p=None,
                     m="Both companies report Net Order Value for quick commerce. However, Swiggy's historical series includes derived whole-percentage discounts; directional comparison is robust.")


def _set_rule(conn, v):
    conn.execute(sa.text("UPDATE comparability_rules SET comparability_tier=:t, adjustment_formula=:a, prohibited_operations=:p, "
                         "methodology_caveats=:m WHERE rule_id=:r"), dict(v, r=RULE_ID))


def _reseed():
    from backend.app.registry.seed import seed_all
    conn = op.get_bind()
    seed_all(conn.connection.dbapi_connection if hasattr(conn.connection, "dbapi_connection") else conn.connection)


def upgrade() -> None:
    from backend.app.registry.registers import apply_conflict_resolutions, apply_correction, swiggy_corrections
    conn = op.get_bind()
    existing = {c["name"] for c in sa.inspect(conn).get_columns("source_conflicts")}
    with op.batch_alter_table("source_conflicts") as b:
        for name, typ in NEW_COLS:
            if name not in existing:
                b.add_column(sa.Column(name, typ, nullable=True))
    apply_conflict_resolutions(conn)

    rows = list(swiggy_corrections().values())
    for r in rows:  # safety first: nothing is changed unless every row matches its registered original state
        cur = conn.execute(sa.text("SELECT value, source_page_id, observation_type FROM metric_observations WHERE observation_id=:o"),
                           {"o": r["observation_id"]}).fetchone()
        if cur is None or abs(float(cur[0]) - float(r["original_value"])) > 1e-9 or cur[1] != r["original_source_page_id"] \
                or cur[2] != r["original_observation_type"]:
            raise RuntimeError(f"{r['correction_id']}: observation is not in its registered original state; aborting")
    for r in rows:
        apply_correction(conn, r)
    from backend.app.services.governance_service import ComparabilityGovernanceEngine as GovernanceService
    new = next(r for r in GovernanceService.CORE_RULES if r["rule_id"] == RULE_ID)
    _set_rule(conn, dict(t=new["comparability_tier"], a=new["adjustment_formula"], p=new["prohibited_operations"], m=new["methodology_caveats"]))
    _reseed()


def downgrade() -> None:
    from backend.app.registry.registers import revert_correction, swiggy_corrections
    conn = op.get_bind()
    for r in swiggy_corrections().values():
        revert_correction(conn, r)
    _set_rule(conn, RULE_ORIGINAL)
    with op.batch_alter_table("source_conflicts") as b:
        for name, _ in NEW_COLS:
            b.drop_column(name)
    # Registry tables are regenerated from the curated specs of whichever code revision is checked out
    # (backend.app.registry.seed.seed_all); run it after checking out the earlier code.
