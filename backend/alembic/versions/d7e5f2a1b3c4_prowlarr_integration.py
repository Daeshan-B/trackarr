"""prowlarr integration: mirror indexers and store connection config

Revision ID: d7e5f2a1b3c4
Revises: c4f1a2b3d5e6
Create Date: 2026-12-23 15:20:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd7e5f2a1b3c4'
down_revision: Union[str, None] = 'c4f1a2b3d5e6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('indexers', sa.Column('prowlarr_id', sa.Integer(), nullable=True))
    op.create_index(op.f('ix_indexers_prowlarr_id'), 'indexers', ['prowlarr_id'], unique=False)
    op.create_table(
        'prowlarr_config',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('url', sa.Text(), nullable=False),
        sa.Column('api_key', sa.Text(), nullable=True),
        sa.Column('enabled', sa.Boolean(), nullable=False),
        sa.Column('last_synced_at', sa.DateTime(), nullable=True),
        sa.Column('last_error', sa.Text(), nullable=True),
        sa.Column('last_indexer_count', sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )


def downgrade() -> None:
    op.drop_table('prowlarr_config')
    op.drop_index(op.f('ix_indexers_prowlarr_id'), table_name='indexers')
    op.drop_column('indexers', 'prowlarr_id')