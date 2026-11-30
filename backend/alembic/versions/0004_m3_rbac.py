"""m3 rbac: permissions, roles, assignments + users.is_platform_admin

Revision ID: 0004_m3_rbac
Revises: 0003_m2_auth
Create Date: 2026-11-24

Additive. Seeds permission catalog and system roles per existing tenant.
Maps memberships → user_roles for owner/admin/member.
"""

from __future__ import annotations

import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.auth.permissions_catalog import (
    PERMISSION_CATALOG,
    SYSTEM_ROLE_PERMISSIONS,
)

revision: str = "0004_m3_rbac"
down_revision: Union[str, Sequence[str], None] = "0003_m2_auth"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "is_platform_admin",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )

    op.create_table(
        "permissions",
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("code", name="permissions_pkey"),
    )

    op.create_table(
        "roles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("is_system", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="roles_tenant_id_fkey"
        ),
        sa.PrimaryKeyConstraint("id", name="roles_pkey"),
        sa.UniqueConstraint("tenant_id", "name", name="uq_roles_tenant_name"),
    )
    op.create_index("ix_roles_tenant_id", "roles", ["tenant_id"], unique=False)

    op.create_table(
        "role_permissions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("permission_code", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["roles.id"],
            name="role_permissions_role_id_fkey",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["permission_code"],
            ["permissions.code"],
            name="role_permissions_permission_code_fkey",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="role_permissions_pkey"),
        sa.UniqueConstraint(
            "role_id", "permission_code", name="uq_role_permissions_role_code"
        ),
    )
    op.create_index(
        "ix_role_permissions_role_id", "role_permissions", ["role_id"], unique=False
    )
    op.create_index(
        "ix_role_permissions_permission_code",
        "role_permissions",
        ["permission_code"],
        unique=False,
    )

    op.create_table(
        "user_roles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("role_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="user_roles_user_id_fkey",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="user_roles_tenant_id_fkey"
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["roles.id"],
            name="user_roles_role_id_fkey",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="user_roles_pkey"),
        sa.UniqueConstraint(
            "user_id",
            "tenant_id",
            "role_id",
            name="uq_user_roles_user_tenant_role",
        ),
    )
    op.create_index("ix_user_roles_user_id", "user_roles", ["user_id"], unique=False)
    op.create_index(
        "ix_user_roles_tenant_id", "user_roles", ["tenant_id"], unique=False
    )
    op.create_index("ix_user_roles_role_id", "user_roles", ["role_id"], unique=False)

    bind = op.get_bind()

    for code, description in PERMISSION_CATALOG:
        bind.execute(
            sa.text(
                """
                INSERT INTO permissions (code, description)
                VALUES (CAST(:code AS VARCHAR(64)), CAST(:description AS TEXT))
                ON CONFLICT (code) DO NOTHING
                """
            ),
            {"code": code, "description": description},
        )

    tenant_ids = [
        row[0]
        for row in bind.execute(sa.text("SELECT id FROM tenants ORDER BY id")).fetchall()
    ]

    for tenant_id in tenant_ids:
        role_ids: dict[str, uuid.UUID] = {}
        for role_name, codes in SYSTEM_ROLE_PERMISSIONS.items():
            role_id = uuid.uuid4()
            bind.execute(
                sa.text(
                    """
                    INSERT INTO roles (id, tenant_id, name, is_system)
                    VALUES (
                      CAST(:id AS UUID),
                      CAST(:tenant_id AS VARCHAR(64)),
                      CAST(:name AS VARCHAR(64)),
                      TRUE
                    )
                    ON CONFLICT (tenant_id, name) DO NOTHING
                    """
                ),
                {
                    "id": str(role_id),
                    "tenant_id": tenant_id,
                    "name": role_name,
                },
            )
            existing = bind.execute(
                sa.text(
                    """
                    SELECT id FROM roles
                    WHERE tenant_id = CAST(:tenant_id AS VARCHAR(64))
                      AND name = CAST(:name AS VARCHAR(64))
                    """
                ),
                {"tenant_id": tenant_id, "name": role_name},
            ).scalar()
            role_ids[role_name] = uuid.UUID(str(existing))
            for code in sorted(codes):
                bind.execute(
                    sa.text(
                        """
                        INSERT INTO role_permissions (id, role_id, permission_code)
                        VALUES (
                          CAST(:id AS UUID),
                          CAST(:role_id AS UUID),
                          CAST(:code AS VARCHAR(64))
                        )
                        ON CONFLICT (role_id, permission_code) DO NOTHING
                        """
                    ),
                    {
                        "id": str(uuid.uuid4()),
                        "role_id": str(role_ids[role_name]),
                        "code": code,
                    },
                )

        members = bind.execute(
            sa.text(
                """
                SELECT user_id, role FROM memberships
                WHERE tenant_id = CAST(:tenant_id AS VARCHAR(64))
                """
            ),
            {"tenant_id": tenant_id},
        ).fetchall()
        for user_id, membership_role in members:
            if membership_role not in role_ids:
                continue
            bind.execute(
                sa.text(
                    """
                    INSERT INTO user_roles (id, user_id, tenant_id, role_id)
                    VALUES (
                      CAST(:id AS UUID),
                      CAST(:user_id AS UUID),
                      CAST(:tenant_id AS VARCHAR(64)),
                      CAST(:role_id AS UUID)
                    )
                    ON CONFLICT (user_id, tenant_id, role_id) DO NOTHING
                    """
                ),
                {
                    "id": str(uuid.uuid4()),
                    "user_id": str(user_id),
                    "tenant_id": tenant_id,
                    "role_id": str(role_ids[membership_role]),
                },
            )


def downgrade() -> None:
    op.drop_index("ix_user_roles_role_id", table_name="user_roles")
    op.drop_index("ix_user_roles_tenant_id", table_name="user_roles")
    op.drop_index("ix_user_roles_user_id", table_name="user_roles")
    op.drop_table("user_roles")

    op.drop_index("ix_role_permissions_permission_code", table_name="role_permissions")
    op.drop_index("ix_role_permissions_role_id", table_name="role_permissions")
    op.drop_table("role_permissions")

    op.drop_index("ix_roles_tenant_id", table_name="roles")
    op.drop_table("roles")

    op.drop_table("permissions")
    op.drop_column("users", "is_platform_admin")
