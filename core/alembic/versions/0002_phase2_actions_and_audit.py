"""Add action workflow, append-only audit log, and pgvector."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "action_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("command", sa.String(length=32), nullable=False),
        sa.Column("arguments", sa.JSON(), nullable=False),
        sa.Column("risk_class", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("approved_by", sa.String(length=128), nullable=True),
        sa.CheckConstraint(
            "status IN ('PENDING_APPROVAL', 'APPROVED', 'REJECTED', "
            "'EXECUTED', 'FAILED')",
            name="ck_action_requests_status",
        ),
        sa.CheckConstraint(
            "risk_class IN ('READ', 'WRITE', 'DESTRUCTIVE', 'PRIVILEGED')",
            name="ck_action_requests_risk_class",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("action_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("actor", sa.String(length=128), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["action_id"], ["action_requests.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "semantic_memories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("memory_kind", sa.String(length=32), nullable=False),
        sa.Column("project_key", sa.String(length=128), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "embedding",
            Vector(768).with_variant(sa.JSON(), "sqlite"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_semantic_memories_project_key",
        "semantic_memories",
        ["project_key"],
    )

    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE audit_logs OWNER TO eos_audit_owner")
        op.execute("REVOKE ALL ON TABLE audit_logs FROM PUBLIC")
        op.execute("GRANT SELECT, INSERT ON TABLE audit_logs TO eos_app")
        op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE action_requests TO eos_app")
        op.execute(
            "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE semantic_memories TO eos_app"
        )
        op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE conversations TO eos_app")
        op.execute("GRANT SELECT, INSERT ON TABLE messages TO eos_app")


def downgrade() -> None:
    op.drop_index("ix_semantic_memories_project_key", table_name="semantic_memories")
    op.drop_table("semantic_memories")
    op.drop_table("audit_logs")
    op.drop_table("action_requests")
