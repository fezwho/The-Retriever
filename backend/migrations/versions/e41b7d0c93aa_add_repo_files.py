"""add repo files

Revision ID: e41b7d0c93aa
Revises: 7c1e5a90d2f4
Create Date: 2026-12-31

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e41b7d0c93aa"
down_revision: str | Sequence[str] | None = "7c1e5a90d2f4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "repo_files",
        sa.Column("repo_id", sa.Uuid(), sa.ForeignKey("repos.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("path", sa.Text(), primary_key=True),
        sa.Column("hash", sa.String(length=64), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("repo_files")
