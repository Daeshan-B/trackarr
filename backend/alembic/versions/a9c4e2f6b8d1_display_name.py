"""users: display name; releases outlive their indexer; drop unused "monitored"

Revision ID: a9c4e2f6b8d1
Revises: f7b1d3e5a9c2
Create Date: 2026-12-23 23:55:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a9c4e2f6b8d1'
down_revision: Union[str, None] = 'f7b1d3e5a9c2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('users', sa.Column('display_name', sa.String(length=64), nullable=True))
    with op.batch_alter_table('releases') as batch:
        batch.alter_column('indexer_id', existing_type=sa.Integer(), nullable=True)
    op.execute("UPDATE tracks SET status = 'wanted' WHERE status = 'monitored'")
    op.drop_column('artists', 'monitored')


def downgrade() -> None:
    op.add_column(
        'artists',
        sa.Column('monitored', sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.execute('DELETE FROM releases WHERE indexer_id IS NULL')
    with op.batch_alter_table('releases') as batch:
        batch.alter_column('indexer_id', existing_type=sa.Integer(), nullable=False)
    op.drop_column('users', 'display_name')
