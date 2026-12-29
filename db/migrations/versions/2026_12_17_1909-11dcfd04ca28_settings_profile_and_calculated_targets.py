"""settings profile and calculated targets

Revision ID: 11dcfd04ca28
Revises: 480641bf6286
Create Date: 2026-12-17 19:09:55.603596

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# revision identifiers, used by Alembic.
revision: str = '11dcfd04ca28'
down_revision: Union[str, Sequence[str], None] = '480641bf6286'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Settings page: the profile the default nutrient targets are calculated from (all optional).
    op.add_column('users', sa.Column('age', mysql.TINYINT(unsigned=True), nullable=True))
    op.add_column('users', sa.Column('sex', sa.Enum('female', 'male', 'other'), nullable=True))
    op.add_column('users', sa.Column('height_cm', sa.Numeric(4, 1), nullable=True))
    op.add_column('users', sa.Column(
        'activity_level', sa.Enum('sedentary', 'light', 'moderate', 'active', 'very_active'), nullable=True))
    op.add_column('users', sa.Column('bmr_kcal', mysql.SMALLINT(unsigned=True), nullable=True))
    op.create_check_constraint('chk_users_age', 'users', 'age IS NULL OR age > 0')
    op.create_check_constraint('chk_users_height', 'users', 'height_cm IS NULL OR height_cm > 0')
    op.create_check_constraint('chk_users_bmr', 'users', 'bmr_kcal IS NULL OR bmr_kcal > 0')

    op.add_column('body_logs', sa.Column('muscle_pct', sa.Numeric(5, 2), nullable=True))
    op.create_check_constraint(
        'chk_body_logs_muscle', 'body_logs', 'muscle_pct IS NULL OR muscle_pct BETWEEN 0 AND 100')

    # Existing targets were typed (or seeded), not calculated.
    op.add_column('user_nutrient_targets', sa.Column(
        'is_calculated', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('user_nutrient_targets', 'is_calculated')
    op.drop_constraint('chk_body_logs_muscle', 'body_logs', type_='check')
    op.drop_column('body_logs', 'muscle_pct')
    for name in ('chk_users_bmr', 'chk_users_height', 'chk_users_age'):
        op.drop_constraint(name, 'users', type_='check')
    for column in ('bmr_kcal', 'activity_level', 'height_cm', 'sex', 'age'):
        op.drop_column('users', column)
