"""per-project engine pins

Revision ID: 20261213_0002
Revises: 20261126_0001
Create Date: 2026-12-13
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision: str = "20261213_0002"
down_revision: Union[str, Sequence[str], None] = "20261126_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNS = (
    ("llm_profile", 64),
    ("llm_model", 200),
    ("image_provider", 64),
    ("image_model", 200),
    ("video_provider", 64),
    ("video_model", 200),
    ("tts_profile", 64),
    ("tts_model", 200),
)


def _existing_columns() -> set[str]:
    return {column["name"] for column in inspect(op.get_bind()).get_columns("projects")}


def upgrade() -> None:
    existing = _existing_columns()
    for name, length in _COLUMNS:
        if name in existing:
            continue
        op.add_column(
            "projects",
            sa.Column(name, sa.String(length), nullable=False, server_default=""),
        )


def downgrade() -> None:
    existing = _existing_columns()
    for name, _length in reversed(_COLUMNS):
        if name in existing:
            op.drop_column("projects", name)
