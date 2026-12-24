"""history: remember who did each action

Revision ID: c2d3e4f5a6b7
Revises: b1d2e3f4a5c6
Create Date: 2026-12-24 19:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c2d3e4f5a6b7'
down_revision: Union[str, None] = 'b1d2e3f4a5c6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('history', sa.Column('user_id', sa.Integer(), nullable=True))
    op.create_index(op.f('ix_history_user_id'), 'history', ['user_id'], unique=False)
    op.create_foreign_key('fk_history_user_id_users', 'history', 'users', ['user_id'], ['id'])


def downgrade() -> None:
    op.drop_constraint('fk_history_user_id_users', 'history', type_='foreignkey')
    op.drop_index(op.f('ix_history_user_id'), table_name='history')
    op.drop_column('history', 'user_id')
