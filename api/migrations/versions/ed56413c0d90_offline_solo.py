"""offline solo

Revision ID: ed56413c0d90
Revises: b0022406f1fe
Create Date: 2026-12-27 12:12:47.041918

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "ed56413c0d90"
down_revision: str | Sequence[str] | None = "b0022406f1fe"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "offline_levels",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("puzzle_id", sa.Uuid(), nullable=False),
        sa.Column("ticket", sa.Uuid(), nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["puzzle_id"],
            ["puzzles.id"],
            name=op.f("fk_offline_levels_puzzle_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_offline_levels_user_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("user_id", "puzzle_id", name=op.f("pk_offline_levels")),
        sa.UniqueConstraint("ticket", name=op.f("uq_offline_levels_ticket")),
    )
    op.add_column("games", sa.Column("client_result_id", sa.Uuid(), nullable=True))
    op.create_unique_constraint("uq_games_client_result", "games", ["user_id", "client_result_id"])
    op.create_check_constraint(
        "offline_is_finished", "games", "client_result_id IS NULL OR status = 'finished'"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f("ck_games_offline_is_finished"), "games", type_="check")
    op.drop_constraint("uq_games_client_result", "games", type_="unique")
    op.drop_column("games", "client_result_id")
    op.drop_table("offline_levels")
