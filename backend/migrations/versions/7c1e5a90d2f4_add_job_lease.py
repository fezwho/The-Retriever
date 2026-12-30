"""add job lease

Revision ID: 7c1e5a90d2f4
Revises: b3dc5ca315b5
Create Date: 2026-12-31

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7c1e5a90d2f4"
down_revision: str | Sequence[str] | None = "b3dc5ca315b5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True))
    # jobs already running get one lease; without it they could never be reclaimed
    op.execute("UPDATE jobs SET lease_until = now() + interval '10 minutes' WHERE status = 'running'")


def downgrade() -> None:
    op.drop_column("jobs", "lease_until")
