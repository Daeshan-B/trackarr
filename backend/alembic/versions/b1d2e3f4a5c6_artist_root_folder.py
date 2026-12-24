"""artists: a per-artist root folder

Revision ID: b1d2e3f4a5c6
Revises: a9c4e2f6b8d1
Create Date: 2026-12-24 17:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b1d2e3f4a5c6'
down_revision: Union[str, None] = 'a9c4e2f6b8d1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('artists', sa.Column('root_folder', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('artists', 'root_folder')
