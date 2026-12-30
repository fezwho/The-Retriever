"""add impact reviews

Revision ID: b83f2c61d7e5
Revises: e41b7d0c93aa
Create Date: 2026-12-31

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b83f2c61d7e5"
down_revision: str | Sequence[str] | None = "e41b7d0c93aa"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "impact_reviews",
        sa.Column("repo_id", sa.Uuid(), sa.ForeignKey("repos.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("text_hash", sa.String(length=64), primary_key=True),
        sa.Column("path", sa.Text(), primary_key=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("commit", sa.String(length=64), nullable=True),
        sa.Column("relevant", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("impact_reviews")
