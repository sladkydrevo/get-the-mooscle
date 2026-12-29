"""nutrition basis per portion

Revision ID: 480641bf6286
Revises: 642877d30a77
Create Date: 2026-12-14 16:05:17.970110

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '480641bf6286'
down_revision: Union[str, Sequence[str], None] = '642877d30a77'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Meals known only per portion, without a weight (data/meals.csv): values are per 1 portion.
    op.alter_column(
        'food_items', 'nutrition_basis',
        existing_type=sa.Enum('100g', '100ml'), type_=sa.Enum('100g', '100ml', 'portion'),
        existing_nullable=False, existing_server_default='100g',
    )


def downgrade() -> None:
    """Downgrade schema."""
    # Fails while any item is still per portion: those can't be expressed per 100 g.
    op.alter_column(
        'food_items', 'nutrition_basis',
        existing_type=sa.Enum('100g', '100ml', 'portion'), type_=sa.Enum('100g', '100ml'),
        existing_nullable=False, existing_server_default='100g',
    )
