"""Productisation 3: users, sessions, audit_events

Revision ID: p21a_users_sessions_audit
Revises: p20a_full_definition_text
Create Date: 2026-12-02

Adds three tables and an append-only trigger set on audit_events (UPDATE and DELETE are rejected by the database).
No user is created: the first administrator is created with `python -m backend.app.security.cli create-admin`.
Downgrade drops the three tables.
"""
from alembic import op

revision = "p21a_users_sessions_audit"
down_revision = "p20a_full_definition_text"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from backend.app.models.security import AuditEvent, Session, User
    bind = op.get_bind()
    for t in (User, Session, AuditEvent):
        t.__table__.create(bind, checkfirst=True)
    op.execute("CREATE TRIGGER IF NOT EXISTS audit_events_no_update BEFORE UPDATE ON audit_events "
               "BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END")
    op.execute("CREATE TRIGGER IF NOT EXISTS audit_events_no_delete BEFORE DELETE ON audit_events "
               "BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END")


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS audit_events_no_update")
    op.execute("DROP TRIGGER IF EXISTS audit_events_no_delete")
    op.drop_table("audit_events")
    op.drop_table("sessions")
    op.drop_table("users")
