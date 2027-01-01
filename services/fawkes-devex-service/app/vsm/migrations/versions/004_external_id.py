"""Where a collected work item came from (#3177)

Revision ID: 004
Revises: 003
Create Date: 2027-01-01 17:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "004"
down_revision: str | None = "003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("work_items", sa.Column("external_id", sa.String(length=300), nullable=True))
    op.create_index(op.f("ix_work_items_external_id"), "work_items", ["external_id"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("ix_work_items_external_id"), table_name="work_items")
    op.drop_column("work_items", "external_id")
