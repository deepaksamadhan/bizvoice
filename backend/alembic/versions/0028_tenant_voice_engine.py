"""Tenant production voice engine selection

Revision ID: 0028_tenant_voice_engine
Revises: 0027_whatsapp_bot_completion
Create Date: 2026-11-25

Existing rows default to premium_realtime (no silent migrate to Economy).
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0028_tenant_voice_engine"
down_revision: Union[str, Sequence[str], None] = "0027_whatsapp_bot_completion"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "tenants",
        sa.Column(
            "voice_engine",
            sa.String(length=32),
            nullable=False,
            server_default="premium_realtime",
        ),
    )


def downgrade() -> None:
    op.drop_column("tenants", "voice_engine")
