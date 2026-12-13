"""per-step chat and render settings

Revision ID: 20261213_0003
Revises: 20261213_0002
Create Date: 2026-12-13
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision: str = "20261213_0003"
down_revision: Union[str, Sequence[str], None] = "20261213_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    project_cols = {column["name"] for column in inspect(bind).get_columns("projects")}
    message_cols = {column["name"] for column in inspect(bind).get_columns("messages")}
    if "render" not in project_cols:
        op.add_column("projects", sa.Column("render", sa.JSON(), nullable=True))
    if "step" not in message_cols:
        op.add_column(
            "messages",
            sa.Column("step", sa.String(32), nullable=False, server_default="story"),
        )


def downgrade() -> None:
    bind = op.get_bind()
    project_cols = {column["name"] for column in inspect(bind).get_columns("projects")}
    message_cols = {column["name"] for column in inspect(bind).get_columns("messages")}
    if "step" in message_cols:
        op.drop_column("messages", "step")
    if "render" in project_cols:
        op.drop_column("projects", "render")
