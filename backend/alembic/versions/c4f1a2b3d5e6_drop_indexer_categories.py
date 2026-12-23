"""drop indexer categories (moved to the global download profile)

Revision ID: c4f1a2b3d5e6
Revises: e748c20eb5ed
Create Date: 2026-12-23 14:45:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c4f1a2b3d5e6'
down_revision: Union[str, None] = 'e748c20eb5ed'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_column('indexers', 'categories')


def downgrade() -> None:
    op.add_column(
        'indexers',
        sa.Column(
            'categories',
            sa.String(length=255),
            nullable=False,
            server_default='3000,3010,3030,3040',
        ),
    )
