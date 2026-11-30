"""Knowledge sources + chunk FK + HNSW index

Revision ID: 0011_knowledge_sources
Revises: 0010_tool_registry
Create Date: 2026-11-24
"""

from __future__ import annotations

import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011_knowledge_sources"
down_revision: Union[str, Sequence[str], None] = "0010_tool_registry"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "knowledge_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("source_type", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("metadata", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id", "name", name="uq_knowledge_sources_tenant_name"
        ),
    )
    op.create_index(
        "ix_knowledge_sources_tenant_id", "knowledge_sources", ["tenant_id"]
    )

    op.add_column(
        "knowledge_chunks",
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_knowledge_chunks_source_id",
        "knowledge_chunks",
        "knowledge_sources",
        ["source_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(
        "ix_knowledge_chunks_source_id", "knowledge_chunks", ["source_id"]
    )

    # Backfill one knowledge_source per distinct (tenant_id, source label)
    conn = op.get_bind()
    pairs = conn.execute(
        sa.text(
            "SELECT DISTINCT tenant_id, COALESCE(NULLIF(TRIM(source), ''), 'faq') "
            "AS source_label FROM knowledge_chunks"
        )
    ).mappings()
    for pair in pairs:
        sid = uuid.uuid4()
        label = pair["source_label"]
        conn.execute(
            sa.text(
                "INSERT INTO knowledge_sources "
                "(id, tenant_id, name, source_type, status, description) "
                "VALUES (:id, :tid, :name, :stype, 'active', :desc) "
                "ON CONFLICT ON CONSTRAINT uq_knowledge_sources_tenant_name DO NOTHING"
            ),
            {
                "id": sid,
                "tid": pair["tenant_id"],
                "name": label,
                "stype": label if label in {"faq", "sop", "policy"} else "document",
                "desc": f"Backfilled from chunk source label '{label}'",
            },
        )
        # Resolve id in case of conflict
        existing = conn.execute(
            sa.text(
                "SELECT id FROM knowledge_sources "
                "WHERE tenant_id = :tid AND name = :name"
            ),
            {"tid": pair["tenant_id"], "name": label},
        ).scalar()
        if existing:
            conn.execute(
                sa.text(
                    "UPDATE knowledge_chunks SET source_id = :sid "
                    "WHERE tenant_id = :tid "
                    "AND COALESCE(NULLIF(TRIM(source), ''), 'faq') = :label "
                    "AND source_id IS NULL"
                ),
                {
                    "sid": existing if isinstance(existing, uuid.UUID) else uuid.UUID(str(existing)),
                    "tid": pair["tenant_id"],
                    "label": label,
                },
            )

    # HNSW cosine index (pgvector); ignore if unsupported in older builds
    op.execute(
        """
        DO $$
        BEGIN
          CREATE INDEX IF NOT EXISTS ix_knowledge_chunks_embedding_hnsw
            ON knowledge_chunks
            USING hnsw (embedding vector_cosine_ops);
        EXCEPTION WHEN OTHERS THEN
          -- Fallback: no index if HNSW unavailable
          NULL;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_knowledge_chunks_embedding_hnsw")
    op.drop_constraint(
        "fk_knowledge_chunks_source_id", "knowledge_chunks", type_="foreignkey"
    )
    op.drop_index("ix_knowledge_chunks_source_id", table_name="knowledge_chunks")
    op.drop_column("knowledge_chunks", "source_id")
    op.drop_table("knowledge_sources")
