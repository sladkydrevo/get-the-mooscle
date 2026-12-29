"""allow meal_type on foods

Revision ID: 642877d30a77
Revises: a341d4708b37
Create Date: 2026-12-05 16:37:00.391881

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = '642877d30a77'
down_revision: Union[str, Sequence[str], None] = 'a341d4708b37'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Ingredients can have a type too (Add ingredient page); without one they count as 'other'.
    op.drop_constraint('chk_food_items_meal_type', 'food_items', type_='check')


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("UPDATE food_items SET meal_type = NULL WHERE item_type <> 'meal'")
    op.create_check_constraint(
        'chk_food_items_meal_type', 'food_items', "item_type = 'meal' OR meal_type IS NULL"
    )
