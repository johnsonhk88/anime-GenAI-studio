"""keep every generated picture and clip

Revision ID: 20261213_0005
Revises: 20261213_0004
Create Date: 2026-12-13
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision: str = "20261213_0005"
down_revision: Union[str, Sequence[str], None] = "20261213_0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if "media_versions" in inspect(bind).get_table_names():
        return
    op.create_table(
        "media_versions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("owner_type", sa.String(32), nullable=False),
        sa.Column("owner_id", sa.String(36), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("path", sa.String(500), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_media_versions_project_id", "media_versions", ["project_id"])
    op.create_index("ix_media_versions_owner_id", "media_versions", ["owner_id"])


def downgrade() -> None:
    bind = op.get_bind()
    if "media_versions" not in inspect(bind).get_table_names():
        return
    op.drop_index("ix_media_versions_owner_id", table_name="media_versions")
    op.drop_index("ix_media_versions_project_id", table_name="media_versions")
    op.drop_table("media_versions")
