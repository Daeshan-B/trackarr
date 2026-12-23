"""releases: remember how long a download has not moved

Revision ID: f7b1d3e5a9c2
Revises: e5a9c3d1f7b8
Create Date: 2026-12-23 23:10:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f7b1d3e5a9c2'
down_revision: Union[str, None] = 'e5a9c3d1f7b8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('releases', sa.Column('last_downloaded', sa.BigInteger(), nullable=True))
    op.add_column(
        'releases',
        sa.Column('stalled_minutes', sa.Integer(), nullable=False, server_default='0'),
    )


def downgrade() -> None:
    op.drop_column('releases', 'stalled_minutes')
    op.drop_column('releases', 'last_downloaded')
