"""initial workflow schema

Revision ID: 20261126_0001
Revises:
Create Date: 2026-11-26
"""

from typing import Sequence, Union

from alembic import op

from app.db.models import Base

revision: str = "20261126_0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
