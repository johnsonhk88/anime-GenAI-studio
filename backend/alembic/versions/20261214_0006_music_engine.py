"""music engine pins

Revision ID: 20261214_0006
Revises: 20261213_0005
Create Date: 2026-12-14
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision: str = "20261214_0006"
down_revision: Union[str, Sequence[str], None] = "20261213_0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("projects")}
    if "music_profile" not in columns:
        op.add_column("projects", sa.Column("music_profile", sa.String(64), nullable=False, server_default=""))
    if "music_model" not in columns:
        op.add_column("projects", sa.Column("music_model", sa.String(200), nullable=False, server_default=""))


def downgrade() -> None:
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("projects")}
    if "music_model" in columns:
        op.drop_column("projects", "music_model")
    if "music_profile" in columns:
        op.drop_column("projects", "music_profile")
