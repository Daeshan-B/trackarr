"""album torrents: keep an album's magnet and song list for later requests

Revision ID: c2e6f8a0b4d7
Revises: a1d4c7e9f2b6
Create Date: 2026-12-23 21:15:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c2e6f8a0b4d7'
down_revision: Union[str, None] = 'a1d4c7e9f2b6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'album_torrents',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('album_id', sa.Integer(), nullable=False),
        sa.Column('indexer_id', sa.Integer(), nullable=True),
        sa.Column('info_hash', sa.String(length=64), nullable=False),
        sa.Column('title', sa.Text(), nullable=False),
        sa.Column('magnet', sa.Text(), nullable=False),
        sa.Column('files', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['album_id'], ['albums.id']),
        sa.ForeignKeyConstraint(['indexer_id'], ['indexers.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_album_torrents_album_id', 'album_torrents', ['album_id'])
    op.create_index('ix_album_torrents_info_hash', 'album_torrents', ['info_hash'], unique=True)


def downgrade() -> None:
    op.drop_table('album_torrents')
