"""uploads belong to a workflow step

Revision ID: 20261213_0004
Revises: 20261213_0003
Create Date: 2026-12-13
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision: str = "20261213_0004"
down_revision: Union[str, Sequence[str], None] = "20261213_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("assets")}
    if "step" not in columns:
        op.add_column("assets", sa.Column("step", sa.String(32), nullable=False, server_default=""))


def downgrade() -> None:
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("assets")}
    if "step" in columns:
        op.drop_column("assets", "step")
