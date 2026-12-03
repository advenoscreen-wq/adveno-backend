"""Scope protected TV settings sessions to the owning app user."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a6b2d8e40c15"
down_revision: str | None = "91f7d8c2b610"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "screen_admin_sessions",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.execute(
        sa.text(
            "UPDATE screen_admin_sessions AS admin_session "
            "SET user_id = screen.user_id "
            "FROM screens AS screen "
            "WHERE screen.id = admin_session.screen_id"
        )
    )
    op.execute(
        sa.text(
            "WITH ranked_pending_pins AS ("
            "SELECT id, row_number() OVER ("
            "PARTITION BY user_id ORDER BY created_at DESC, id DESC"
            ") AS position FROM screen_admin_sessions "
            "WHERE token_hash IS NULL AND revoked_at IS NULL) "
            "UPDATE screen_admin_sessions AS admin_session "
            "SET revoked_at = now() FROM ranked_pending_pins "
            "WHERE admin_session.id = ranked_pending_pins.id "
            "AND ranked_pending_pins.position > 1"
        )
    )
    op.alter_column("screen_admin_sessions", "user_id", nullable=False)
    op.create_foreign_key(
        "fk_screen_admin_sessions_user_id_app_users",
        "screen_admin_sessions",
        "app_users",
        ["user_id"],
        ["id"],
        source_schema=None,
        referent_schema="public",
        ondelete="CASCADE",
    )
    op.drop_index(
        "uq_screen_admin_sessions_pending_pin_per_screen",
        table_name="screen_admin_sessions",
    )
    op.drop_index(
        "ix_screen_admin_sessions_screen_created",
        table_name="screen_admin_sessions",
    )
    op.drop_constraint(
        "screen_admin_sessions_screen_id_fkey",
        "screen_admin_sessions",
        type_="foreignkey",
    )
    op.drop_column("screen_admin_sessions", "screen_id")
    op.create_index(
        "ix_screen_admin_sessions_user_created",
        "screen_admin_sessions",
        ["user_id", "created_at"],
    )
    op.create_index(
        "uq_screen_admin_sessions_pending_pin_per_user",
        "screen_admin_sessions",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("token_hash IS NULL AND revoked_at IS NULL"),
    )


def downgrade() -> None:
    invalid_mapping = (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT admin_session.id FROM screen_admin_sessions AS admin_session "
                "LEFT JOIN screens AS screen ON screen.user_id = admin_session.user_id "
                "GROUP BY admin_session.id HAVING count(screen.id) != 1 LIMIT 1"
            )
        )
        .scalar_one_or_none()
    )
    if invalid_mapping is not None:
        raise RuntimeError(
            "Cannot downgrade user-scoped admin sessions when their user does not own "
            "exactly one screen."
        )

    op.add_column(
        "screen_admin_sessions",
        sa.Column("screen_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.execute(
        sa.text(
            "UPDATE screen_admin_sessions AS admin_session "
            "SET screen_id = screen.id FROM screens AS screen "
            "WHERE screen.user_id = admin_session.user_id"
        )
    )
    op.alter_column("screen_admin_sessions", "screen_id", nullable=False)
    op.drop_index(
        "uq_screen_admin_sessions_pending_pin_per_user",
        table_name="screen_admin_sessions",
    )
    op.drop_index(
        "ix_screen_admin_sessions_user_created",
        table_name="screen_admin_sessions",
    )
    op.drop_constraint(
        "fk_screen_admin_sessions_user_id_app_users",
        "screen_admin_sessions",
        type_="foreignkey",
    )
    op.drop_column("screen_admin_sessions", "user_id")
    op.create_foreign_key(
        "screen_admin_sessions_screen_id_fkey",
        "screen_admin_sessions",
        "screens",
        ["screen_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(
        "ix_screen_admin_sessions_screen_created",
        "screen_admin_sessions",
        ["screen_id", "created_at"],
    )
    op.create_index(
        "uq_screen_admin_sessions_pending_pin_per_screen",
        "screen_admin_sessions",
        ["screen_id"],
        unique=True,
        postgresql_where=sa.text("token_hash IS NULL AND revoked_at IS NULL"),
    )
