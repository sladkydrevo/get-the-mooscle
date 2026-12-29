"""drop alcohol_g

Revision ID: 3f1a9b2c7d4e
Revises: c6d8c01f8a8b
Create Date: 2026-11-24 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3f1a9b2c7d4e'
down_revision: Union[str, Sequence[str], None] = 'c6d8c01f8a8b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Frozen copy of db.models.NUTRIENT_CODES at the time of this migration.
# Don't import it from the models: a migration must keep doing the same thing.
NUTRIENT_CODES = (
    "kcal", "kj", "protein_g", "carbohydrates_g", "sugar_g", "fibre_g",
    "fat_g", "saturated_fat_g", "monounsaturated_fat_g", "polyunsaturated_fat_g",
    "trans_fat_g", "omega3_g", "omega6_g", "omega9_g", "cholesterol_mg",
    "salt_g", "sodium_mg",
    "vitamin_a_ug", "vitamin_d_ug", "vitamin_e_mg", "vitamin_k_ug", "vitamin_c_mg",
    "vitamin_b1_mg", "vitamin_b2_mg", "vitamin_b3_mg", "vitamin_b5_mg",
    "vitamin_b6_mg", "vitamin_b7_ug", "vitamin_b9_ug", "vitamin_b12_ug",
    "calcium_mg", "phosphorus_mg", "magnesium_mg", "potassium_mg",
    "iron_mg", "zinc_mg", "iodine_ug", "selenium_ug", "copper_mg",
    "caffeine_mg",
)
OLD_NUTRIENT_CODES = NUTRIENT_CODES[:17] + ("alcohol_g",) + NUTRIENT_CODES[17:]


def in_list(codes: tuple[str, ...]) -> str:
    return ", ".join(f"'{c}'" for c in codes)


def replace_check(codes: tuple[str, ...]) -> None:
    op.drop_constraint('chk_users_extra_heart_nutrient', 'users', type_='check')
    op.create_check_constraint(
        'chk_users_extra_heart_nutrient',
        'users',
        f"extra_heart_nutrient IS NULL OR extra_heart_nutrient IN ({in_list(codes)})",
    )


def upgrade() -> None:
    """Upgrade schema."""
    # Rows pointing at alcohol_g would break the new CHECK / be left dangling.
    op.execute("UPDATE users SET extra_heart_nutrient = NULL WHERE extra_heart_nutrient = 'alcohol_g'")
    op.execute("DELETE FROM user_nutrient_targets WHERE nutrient_code = 'alcohol_g'")
    replace_check(NUTRIENT_CODES)
    op.drop_column('food_items', 'alcohol_g')


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column('food_items', sa.Column('alcohol_g', sa.Numeric(precision=9, scale=3), nullable=True))
    replace_check(OLD_NUTRIENT_CODES)
