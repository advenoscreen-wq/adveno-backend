"""Persist screen WebSocket connection state.

Revision ID: f8c13a2d904b
Revises: b7a3d8e29f41
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f8c13a2d904b"
down_revision: str | None = "b7a3d8e29f41"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "screens",
        sa.Column(
            "connection_status",
            sa.String(length=20),
            server_default="DISCONNECTED",
            nullable=False,
        ),
    )
    op.add_column("screens", sa.Column("connection_id", sa.Uuid(), nullable=True))
    op.create_check_constraint(
        "ck_screens_connection_state",
        "screens",
        "(connection_status = 'CONNECTED' AND connection_id IS NOT NULL) OR "
        "(connection_status = 'DISCONNECTED' AND connection_id IS NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_screens_connection_state", "screens", type_="check")
    op.drop_column("screens", "connection_id")
    op.drop_column("screens", "connection_status")
