"""portions, recipe steps, ingredient overrides

Revision ID: a341d4708b37
Revises: 3f1a9b2c7d4e
Create Date: 2026-11-25 15:29:49.579368

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# revision identifiers, used by Alembic.
revision: str = 'a341d4708b37'
down_revision: Union[str, Sequence[str], None] = '3f1a9b2c7d4e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UNIT_TABLES = ('meal_ingredients', 'daily_entries')


def rename_portion_columns(old: str, new: str) -> None:
    """Rename food_items.<old>_size/_unit/_label and rebuild the CHECKs that use them."""
    # MySQL won't rename a column a CHECK constraint uses.
    op.drop_constraint('chk_food_items_nutrition_basis', 'food_items', type_='check')
    op.drop_constraint(f'chk_food_items_{old}', 'food_items', type_='check')
    op.alter_column('food_items', f'{old}_size', new_column_name=f'{new}_size',
                    existing_type=sa.Numeric(precision=9, scale=2), existing_nullable=True)
    op.alter_column('food_items', f'{old}_unit', new_column_name=f'{new}_unit',
                    existing_type=sa.Enum('g', 'ml'), existing_nullable=True)
    op.alter_column('food_items', f'{old}_label', new_column_name=f'{new}_label',
                    existing_type=sa.String(length=60), existing_nullable=True)
    op.create_check_constraint(f'chk_food_items_{new}', 'food_items',
                               f'{new}_size IS NULL OR {new}_size > 0')
    op.create_check_constraint(
        'chk_food_items_nutrition_basis', 'food_items',
        f"({new}_size IS NULL AND {new}_unit IS NULL)"
        f" OR ({new}_size IS NOT NULL AND"
        f" ((nutrition_basis = '100g' AND {new}_unit = 'g')"
        f" OR (nutrition_basis = '100ml' AND {new}_unit = 'ml')))",
    )


def rename_unit_value(old: str, new: str) -> None:
    """Rename the quantity unit value <old> to <new> in the journal and meal ingredients."""
    for table in UNIT_TABLES:
        op.alter_column(table, 'unit', type_=sa.Enum('g', 'ml', old, new),
                        existing_nullable=False, existing_server_default='g')
        op.execute(f"UPDATE {table} SET unit = '{new}' WHERE unit = '{old}'")
        op.alter_column(table, 'unit', type_=sa.Enum('g', 'ml', new),
                        existing_nullable=False, existing_server_default='g')


def upgrade() -> None:
    """Upgrade schema."""
    rename_portion_columns('serving', 'portion')
    rename_unit_value('serving', 'portion')

    # recipe (one text) -> recipe_steps (JSON array of step texts).
    # Raw SQL so the column keeps recipe's place (op.add_column can't say AFTER).
    op.execute("ALTER TABLE food_items ADD COLUMN recipe_steps JSON NULL AFTER meal_type")
    op.execute("UPDATE food_items SET recipe_steps = JSON_ARRAY(recipe) WHERE recipe IS NOT NULL")
    op.drop_column('food_items', 'recipe')
    op.create_check_constraint('chk_food_items_recipe_steps', 'food_items',
                               "recipe_steps IS NULL OR JSON_TYPE(recipe_steps) = 'ARRAY'")

    op.create_table(
        'meal_ingredient_overrides',
        sa.Column('meal_ingredient_id', mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column('nutrient_code', sa.String(length=40), nullable=False),
        sa.Column('value', sa.Numeric(precision=9, scale=3), nullable=False),
        sa.CheckConstraint('value >= 0', name='chk_meal_ingredient_overrides_value'),
        sa.ForeignKeyConstraint(['meal_ingredient_id'], ['meal_ingredients.id'],
                                name='fk_meal_ingredient_overrides_ingredient', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('meal_ingredient_id', 'nutrient_code'),
        mysql_charset='utf8mb4',
        mysql_engine='InnoDB',
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('meal_ingredient_overrides')

    # Steps are joined into one text, one step per line.
    op.drop_constraint('chk_food_items_recipe_steps', 'food_items', type_='check')
    op.execute("ALTER TABLE food_items ADD COLUMN recipe TEXT NULL AFTER meal_type")
    op.execute(
        "UPDATE food_items f SET recipe = ("
        " SELECT GROUP_CONCAT(s.step ORDER BY s.n SEPARATOR '\\n')"
        " FROM JSON_TABLE(f.recipe_steps, '$[*]' COLUMNS (n FOR ORDINALITY, step TEXT PATH '$')) s"
        ") WHERE recipe_steps IS NOT NULL"
    )
    op.drop_column('food_items', 'recipe_steps')

    rename_unit_value('portion', 'serving')
    rename_portion_columns('portion', 'serving')
