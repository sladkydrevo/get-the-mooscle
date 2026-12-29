"""admin, journal copies, food pieces

Revision ID: 20e3e8f694e0
Revises: 11dcfd04ca28
Create Date: 2026-12-21 22:23:32.905857

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# revision identifiers, used by Alembic.
revision: str = '20e3e8f694e0'
down_revision: Union[str, Sequence[str], None] = '11dcfd04ca28'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ID = mysql.BIGINT(unsigned=True)
OLD_UNITS = sa.Enum('g', 'ml', 'portion')
NEW_UNITS = sa.Enum('g', 'ml', 'portion', 'piece')
# (table, its food column): the tables whose amounts can be in pieces
AMOUNT_TABLES = (('daily_entries', 'food_item_id'), ('meal_ingredients', 'food_id'))


def upgrade() -> None:
    """Upgrade schema."""
    # An admin can edit every ingredient.
    op.add_column('users', sa.Column('is_admin', sa.Boolean(), nullable=False, server_default=sa.false()))

    # A hidden copy of an item as it was before an edit, for the old journal entries.
    op.add_column('food_items', sa.Column('copy_of_id', ID, nullable=True))
    op.create_foreign_key('fk_food_items_copy_of', 'food_items', 'food_items', ['copy_of_id'], ['id'])

    # A food's piece sizes ("big piece" 60 g).
    op.create_table(
        'food_pieces',
        sa.Column('id', ID, autoincrement=True, nullable=False),
        sa.Column('food_item_id', ID, nullable=False),
        sa.Column('name', sa.String(40), nullable=False),
        sa.Column('size', sa.Numeric(9, 2), nullable=False),
        sa.Column('position', mysql.SMALLINT(unsigned=True), nullable=False, server_default=sa.text('1')),
        sa.CheckConstraint('size > 0', name='chk_food_pieces_size'),
        sa.ForeignKeyConstraint(['food_item_id'], ['food_items.id'], name='fk_food_pieces_food_item', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        mysql_engine='InnoDB',
        mysql_charset='utf8mb4',
    )
    op.create_index('ix_food_pieces_food_item', 'food_pieces', ['food_item_id', 'position'])
    for table, _ in AMOUNT_TABLES:
        op.alter_column(table, 'unit', existing_type=OLD_UNITS, type_=NEW_UNITS,
                        existing_nullable=False, existing_server_default=sa.text("'g'"))
        op.add_column(table, sa.Column('food_piece_id', ID, nullable=True))
        op.create_foreign_key(f'fk_{table}_food_piece', table, 'food_pieces', ['food_piece_id'], ['id'])
        op.create_check_constraint(f'chk_{table}_piece', table, "(unit = 'piece') = (food_piece_id IS NOT NULL)")

    # A food's portion size becomes its piece "piece"; amounts in its portions become pieces.
    # Meals keep their portions.
    op.execute(
        "INSERT INTO food_pieces (food_item_id, name, size, position)"
        " SELECT id, 'piece', portion_size, 1 FROM food_items WHERE item_type = 'food' AND portion_size IS NOT NULL"
    )
    for table, food_column in AMOUNT_TABLES:
        op.execute(
            f"UPDATE {table} t JOIN food_pieces p ON p.food_item_id = t.{food_column}"
            f" SET t.unit = 'piece', t.food_piece_id = p.id WHERE t.unit = 'portion'"
        )
    op.execute(
        "UPDATE food_items SET portion_size = NULL, portion_unit = NULL"
        " WHERE item_type = 'food' AND portion_size IS NOT NULL"
    )


def downgrade() -> None:
    """Downgrade schema."""
    # Each food's first piece becomes its portion; amounts in its first piece become portions,
    # in its other pieces grams or ml.
    op.execute(
        "UPDATE food_items f JOIN food_pieces p ON p.food_item_id = f.id"
        " AND p.id = (SELECT MIN(p2.id) FROM food_pieces p2 WHERE p2.food_item_id = f.id"
        "   AND p2.position = (SELECT MIN(p3.position) FROM food_pieces p3 WHERE p3.food_item_id = f.id))"
        " SET f.portion_size = p.size, f.portion_unit = IF(f.nutrition_basis = '100ml', 'ml', 'g')"
    )
    for table, food_column in AMOUNT_TABLES:
        op.execute(
            f"UPDATE {table} t JOIN food_pieces p ON p.id = t.food_piece_id JOIN food_items f ON f.id = t.{food_column}"
            " SET t.quantity = IF(p.size = f.portion_size, t.quantity, t.quantity * p.size),"
            "     t.unit = IF(p.size = f.portion_size, 'portion', IF(f.nutrition_basis = '100ml', 'ml', 'g')),"
            "     t.food_piece_id = NULL"
        )
    for table, _ in AMOUNT_TABLES:
        op.drop_constraint(f'chk_{table}_piece', table, type_='check')
        op.drop_constraint(f'fk_{table}_food_piece', table, type_='foreignkey')
        op.drop_column(table, 'food_piece_id')
        op.alter_column(table, 'unit', existing_type=NEW_UNITS, type_=OLD_UNITS,
                        existing_nullable=False, existing_server_default=sa.text("'g'"))
    op.drop_table('food_pieces')
    op.drop_constraint('fk_food_items_copy_of', 'food_items', type_='foreignkey')
    op.drop_column('food_items', 'copy_of_id')
    op.drop_column('users', 'is_admin')
