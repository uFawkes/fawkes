"""Spec stages and a component on work items (#3177)

Revision ID: 003
Revises: 002
Create Date: 2026-12-30 08:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "003"
down_revision: str | None = "002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (old name, new name, new type), by the order 001 seeded them. Renaming keeps stage ids, so transitions stay valid.
STAGES = [
    ("Backlog", "Work item", "backlog"),
    ("Analysis", "Commit", "development"),
    ("Development", "Pull request", "testing"),
    ("Testing", "Build", "testing"),
    ("Deployment", "Deploy to staging", "deployment"),
    ("Production", "Promotion to production", "production"),
]
OLD_TYPES = {"Backlog": "backlog", "Analysis": "analysis", "Development": "development"}


def upgrade() -> None:
    op.add_column("work_items", sa.Column("component", sa.String(length=200), nullable=True))
    op.create_index(op.f("ix_work_items_component"), "work_items", ["component"], unique=False)
    for old, new, stage_type in STAGES:
        op.execute(
            sa.text("UPDATE stages SET name = :new, type = CAST(:type AS stagetype) WHERE name = :old").bindparams(
                old=old, new=new, type=stage_type
            )
        )


def downgrade() -> None:
    for old, new, _ in STAGES:
        stage_type = OLD_TYPES.get(old, old.lower())
        op.execute(
            sa.text("UPDATE stages SET name = :old, type = CAST(:type AS stagetype) WHERE name = :new").bindparams(
                old=old, new=new, type=stage_type
            )
        )
    op.drop_index(op.f("ix_work_items_component"), table_name="work_items")
    op.drop_column("work_items", "component")
