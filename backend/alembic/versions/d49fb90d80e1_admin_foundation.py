"""Phase 6A administrator role foundation and immutable audit records.

Revision ID: d49fb90d80e1
Revises: c49493d2668a
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d49fb90d80e1"
down_revision: Union[str, None] = "c49493d2668a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("admin_role", sa.String(length=32), nullable=True))
    op.create_index("ix_users_admin_role", "users", ["admin_role"], unique=False)

    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            """
            CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
            RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'audit_logs are immutable';
            END;
            $$;
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_audit_logs_immutable
            BEFORE UPDATE OR DELETE ON audit_logs
            FOR EACH ROW EXECUTE FUNCTION prevent_audit_log_mutation();
            """
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_immutable ON audit_logs")
        op.execute("DROP FUNCTION IF EXISTS prevent_audit_log_mutation()")
    op.drop_index("ix_users_admin_role", table_name="users")
    op.drop_column("users", "admin_role")
