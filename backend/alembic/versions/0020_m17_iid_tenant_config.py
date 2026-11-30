"""IID as tenant config: one Biz CRM preset connection per tenant

Revision ID: 0020_m17_iid_tenant_config
Revises: 0019_m16_analytics
Create Date: 2026-11-24
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0020_m17_iid_tenant_config"
down_revision: Union[str, Sequence[str], None] = "0019_m16_analytics"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # IID/Biz CRM is configured through the Integration Engine only.
    # Enforce at most one provider=biz_crm connection per tenant (idempotent preset).
    op.create_index(
        "uq_integration_connections_tenant_biz_crm",
        "integration_connections",
        ["tenant_id"],
        unique=True,
        postgresql_where="provider = 'biz_crm'",
    )


def downgrade() -> None:
    op.drop_index(
        "uq_integration_connections_tenant_biz_crm",
        table_name="integration_connections",
    )
