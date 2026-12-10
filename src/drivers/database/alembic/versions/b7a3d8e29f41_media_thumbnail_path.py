"""Persist generated media thumbnail object paths."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7a3d8e29f41"
down_revision: str | None = "a6b2d8e40c15"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("media_assets", sa.Column("thumbnail_path", sa.String(length=1024)))


def downgrade() -> None:
    op.drop_column("media_assets", "thumbnail_path")
