"""balance carry-over setting

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-07 00:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # v1.4 CO1: on by default. Plain ADD COLUMN (no table rebuild).
    op.execute("ALTER TABLE settings ADD COLUMN carry_over BOOLEAN DEFAULT 1 NOT NULL")
    op.execute("ALTER TABLE settings ADD COLUMN carry_from DATE")
    # CO3: an existing install starts carrying after the period that is current now.
    op.execute(
        "UPDATE settings SET carry_from = (SELECT MAX(start_date) FROM periods"
        " WHERE start_date <= date('now', 'localtime'))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE settings DROP COLUMN carry_from")
    op.execute("ALTER TABLE settings DROP COLUMN carry_over")
