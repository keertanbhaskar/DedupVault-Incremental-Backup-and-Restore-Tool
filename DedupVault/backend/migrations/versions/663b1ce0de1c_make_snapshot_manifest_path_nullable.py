
"""make snapshot manifest path nullable

Revision ID: 663b1ce0de1c
Revises: d9675abdb7ee
Create Date: 2026-11-17 22:06:00.698071
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "663b1ce0de1c"
down_revision: Union[str, Sequence[str], None] = "d9675abdb7ee"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Make selected columns nullable."""

    dialect = op.get_bind().dialect.name

    if dialect == "sqlite":
        with op.batch_alter_table("backups", recreate="always") as batch_op:
            batch_op.alter_column(
                "error_message",
                existing_type=sa.Text(),
                nullable=True,
            )

        with op.batch_alter_table("snapshots", recreate="always") as batch_op:
            batch_op.alter_column(
                "manifest_path",
                existing_type=sa.Text(),
                nullable=True,
            )

    else:
        op.alter_column(
            "backups",
            "error_message",
            existing_type=sa.Text(),
            nullable=True,
        )

        op.alter_column(
            "snapshots",
            "manifest_path",
            existing_type=sa.Text(),
            nullable=True,
        )


def downgrade() -> None:
    """Restore selected columns to NOT NULL."""

    dialect = op.get_bind().dialect.name

    if dialect == "sqlite":
        with op.batch_alter_table("snapshots", recreate="always") as batch_op:
            batch_op.alter_column(
                "manifest_path",
                existing_type=sa.Text(),
                nullable=False,
            )

        with op.batch_alter_table("backups", recreate="always") as batch_op:
            batch_op.alter_column(
                "error_message",
                existing_type=sa.Text(),
                nullable=False,
            )

    else:
        op.alter_column(
            "snapshots",
            "manifest_path",
            existing_type=sa.Text(),
            nullable=False,
        )

        op.alter_column(
            "backups",
            "error_message",
            existing_type=sa.Text(),
            nullable=False,
        )
