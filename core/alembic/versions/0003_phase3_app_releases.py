"""Add app releases and append-only app events (Phase 3)."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "app_releases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=40), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("template", sa.String(length=64), nullable=False),
        sa.Column("manifest", sa.JSON(), nullable=False),
        sa.Column("manifest_hash", sa.String(length=71), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("approved_by", sa.String(length=128), nullable=True),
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
        sa.CheckConstraint(
            "status IN ('PENDING_APPROVAL', 'APPROVED', 'DEPLOYING', 'LIVE', "
            "'FAILED', 'SUPERSEDED', 'ROLLED_BACK')",
            name="ck_app_releases_status",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug", "version", name="uq_app_releases_slug_version"),
    )
    op.create_index("ix_app_releases_slug", "app_releases", ["slug"])
    op.create_table(
        "app_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("release_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("actor", sa.String(length=128), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["release_id"], ["app_releases.id"]),
        sa.PrimaryKeyConstraint("id"),
    )

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        # Los eventos son solo de añadir; su propietario no es el rol de la app.
        op.execute("ALTER TABLE app_events OWNER TO eos_audit_owner")
        op.execute("REVOKE ALL ON TABLE app_events FROM PUBLIC")
        op.execute("GRANT SELECT, INSERT ON TABLE app_events TO eos_app")
        op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE app_releases TO eos_app")


def downgrade() -> None:
    op.drop_table("app_events")
    op.drop_index("ix_app_releases_slug", table_name="app_releases")
    op.drop_table("app_releases")
