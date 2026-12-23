"""indexer health: record reachability for the indexers page

Revision ID: b8c3d4e5f6a7
Revises: d7e5f2a1b3c4
Create Date: 2026-12-23 16:30:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b8c3d4e5f6a7'
down_revision: Union[str, None] = 'd7e5f2a1b3c4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('indexers', sa.Column('last_error', sa.Text(), nullable=True))
    op.add_column('indexers', sa.Column('last_checked_at', sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column('indexers', 'last_checked_at')
    op.drop_column('indexers', 'last_error')