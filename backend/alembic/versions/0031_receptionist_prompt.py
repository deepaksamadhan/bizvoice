"""Apply Indian female receptionist lead-qualification prompt

Revision ID: 0031_receptionist_prompt
Revises: 0030_raya_style_prompt
Create Date: 2026-11-26
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.agents.receptionist_prompt import (
    RECEPTIONIST_GREETING,
    RECEPTIONIST_INSTRUCTIONS,
)

revision: str = "0031_receptionist_prompt"
down_revision: Union[str, Sequence[str], None] = "0030_raya_style_prompt"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    conn.execute(
        sa.text(
            "UPDATE agent_versions SET system_prompt = :prompt "
            "WHERE status = 'published'"
        ),
        {"prompt": RECEPTIONIST_INSTRUCTIONS},
    )
    conn.execute(
        sa.text(
            "UPDATE agents SET system_prompt = :prompt, greeting = :greeting "
            "WHERE published_version_id IS NOT NULL OR is_default = true"
        ),
        {
            "prompt": RECEPTIONIST_INSTRUCTIONS,
            "greeting": RECEPTIONIST_GREETING,
        },
    )
    # Tenant-level overrides that previously forced the old Priya language script.
    conn.execute(
        sa.text(
            "UPDATE tenants SET system_prompt = :prompt, greeting = :greeting "
            "WHERE system_prompt IS NOT NULL OR greeting IS NOT NULL"
        ),
        {
            "prompt": RECEPTIONIST_INSTRUCTIONS,
            "greeting": RECEPTIONIST_GREETING,
        },
    )


def downgrade() -> None:
    pass
