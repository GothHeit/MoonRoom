"""add device login kind

Revision ID: a4c6e8f0b2d5
Revises: d3f5a7c9e1b4
Create Date: 2026-12-04 00:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a4c6e8f0b2d5"
down_revision: str | Sequence[str] | None = "d3f5a7c9e1b4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Codes asked for before this all came from TVs.
    op.add_column(
        "device_logins",
        sa.Column("kind", sa.String(length=16), server_default="tv", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("device_logins", "kind")
