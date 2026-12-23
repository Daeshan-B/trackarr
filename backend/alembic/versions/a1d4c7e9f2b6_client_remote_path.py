"""download client remote path: where the client itself sees the download folder

Revision ID: a1d4c7e9f2b6
Revises: b8c3d4e5f6a7
Create Date: 2026-12-23 20:45:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1d4c7e9f2b6'
down_revision: Union[str, None] = 'b8c3d4e5f6a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('download_clients', sa.Column('remote_path', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('download_clients', 'remote_path')
