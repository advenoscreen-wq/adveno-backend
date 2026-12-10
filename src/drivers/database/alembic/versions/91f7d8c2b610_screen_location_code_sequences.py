"""Add screen location and readable screen-code counters."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "91f7d8c2b610"
down_revision: str | None = "6e2d9f3a4b71"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("screens", sa.Column("location", sa.String(length=255), nullable=True))
    op.create_table(
        "screen_code_sequences",
        sa.Column("prefix", sa.String(length=3), nullable=False),
        sa.Column("last_number", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("prefix", name="pk_screen_code_sequences"),
    )


def downgrade() -> None:
    op.drop_table("screen_code_sequences")
    op.drop_column("screens", "location")
