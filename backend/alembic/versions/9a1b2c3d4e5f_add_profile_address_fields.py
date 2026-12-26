"""add_profile_address_fields

Revision ID: 9a1b2c3d4e5f
Revises: 675d2357a56c
Create Date: 2026-12-26 20:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "9a1b2c3d4e5f"
down_revision: Union[str, Sequence[str], None] = "675d2357a56c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("user_profiles", sa.Column("phone", sa.String(length=32), nullable=True))
    op.add_column("user_profiles", sa.Column("landmark", sa.String(length=160), nullable=True))
    op.add_column("user_profiles", sa.Column("postal_code", sa.String(length=20), nullable=True))


def downgrade() -> None:
    op.drop_column("user_profiles", "postal_code")
    op.drop_column("user_profiles", "landmark")
    op.drop_column("user_profiles", "phone")
