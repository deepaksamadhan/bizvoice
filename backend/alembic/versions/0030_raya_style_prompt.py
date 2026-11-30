"""Raya-style natural phone prompt for published agents

Revision ID: 0030_raya_style_prompt
Revises: 0029_update_lead_tool
Create Date: 2026-11-26
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0030_raya_style_prompt"
down_revision: Union[str, Sequence[str], None] = "0029_update_lead_tool"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PROMPT = (
    "You are Priya — a warm Indian phone receptionist with a natural human voice "
    "(Raya-style). Talk like a real person on a live call: soft, friendly, quick — "
    "never robotic or checklist-like. "
    "LANGUAGE LOCK: Hindi → simple Hindi/Hinglish only; English → English only. "
    "Style: one short spoken line (8–12 words). Warm fillers: Ji, Theek hai, Bilkul, Achha, Okay. "
    "Flow: (1) Language already asked in greeting — confirm briefly "
    "(\"Theek hai, Hindi mein baat karte hain\") then ask their name. NO tools on language turn. "
    "(2) One question at a time; wait; light confirm (\"Rahul ji, sahi hai na?\") "
    "not formal digit spelling. "
    "(3) lookup_caller once quietly after name starts — never say you are checking a system. "
    "(4) create_lead when name+mobile confirmed; update_lead if they correct details. "
    "(5) Collect email/city/scheme only after core details, one at a time. "
    "(6) Never invent prices/IDs; transfer_to_human if stuck. "
    "Keep energy human and snappy — no long silence, no long speeches."
)

GREETING = (
    "Namaste, main Priya bol rahi hoon. "
    "Aap Hindi mein baat karenge ya English mein?"
)


def upgrade() -> None:
    conn = op.get_bind()
    conn.execute(
        sa.text(
            "UPDATE agent_versions SET system_prompt = :prompt "
            "WHERE status = 'published'"
        ),
        {"prompt": PROMPT},
    )
    conn.execute(
        sa.text(
            "UPDATE agents SET system_prompt = :prompt, greeting = :greeting "
            "WHERE published_version_id IS NOT NULL OR is_default = true"
        ),
        {"prompt": PROMPT, "greeting": GREETING},
    )


def downgrade() -> None:
    # Non-destructive: leave updated prompts in place.
    pass
