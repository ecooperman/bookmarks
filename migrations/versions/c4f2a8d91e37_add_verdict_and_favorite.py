"""add verdict and favorite to bookmarks

Revision ID: c4f2a8d91e37
Revises: 815d40181f21
Create Date: 2026-12-03 22:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c4f2a8d91e37'
down_revision: Union[str, Sequence[str], None] = '815d40181f21'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('bookmarks', schema=None) as batch_op:
        batch_op.add_column(sa.Column('verdict', sa.String(), server_default='', nullable=False))
        batch_op.add_column(sa.Column('favorite', sa.Boolean(), server_default=sa.false(), nullable=False))
        batch_op.create_index(batch_op.f('ix_bookmarks_verdict'), ['verdict'], unique=False)
        batch_op.create_index(batch_op.f('ix_bookmarks_favorite'), ['favorite'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('bookmarks', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_bookmarks_favorite'))
        batch_op.drop_index(batch_op.f('ix_bookmarks_verdict'))
        batch_op.drop_column('favorite')
        batch_op.drop_column('verdict')
