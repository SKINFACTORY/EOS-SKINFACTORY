"""Estado RETIRED para releases de apps retiradas.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

_OLD = (
    "status IN ('PENDING_APPROVAL', 'APPROVED', 'DEPLOYING', 'LIVE', "
    "'FAILED', 'SUPERSEDED', 'ROLLED_BACK')"
)
_NEW = (
    "status IN ('PENDING_APPROVAL', 'APPROVED', 'DEPLOYING', 'LIVE', "
    "'FAILED', 'SUPERSEDED', 'ROLLED_BACK', 'RETIRED')"
)


def upgrade() -> None:
    with op.batch_alter_table("app_releases") as batch:
        batch.drop_constraint("ck_app_releases_status", type_="check")
        batch.create_check_constraint("ck_app_releases_status", sa.text(_NEW))


def downgrade() -> None:
    with op.batch_alter_table("app_releases") as batch:
        batch.drop_constraint("ck_app_releases_status", type_="check")
        batch.create_check_constraint("ck_app_releases_status", sa.text(_OLD))
