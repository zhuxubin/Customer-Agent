"""add product pet_type

Revision ID: b7e1c9d24a10
Revises: a2ddd45f51d7
Create Date: 2026-12-20 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "b7e1c9d24a10"
down_revision: Union[str, None] = "a2ddd45f51d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column("pet_type", sa.String(length=8), server_default="both", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("products", "pet_type")
