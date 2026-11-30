"""Saved CRM views and contact form definitions (HubSpot-style)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class CrmView(Base):
    __tablename__ = "crm_views"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("tenants.id"), nullable=False, index=True
    )
    object_type: Mapped[str] = mapped_column(String(32), nullable=False)  # contact|lead
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    view_type: Mapped[str] = mapped_column(String(16), nullable=False, default="table")
    filters_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    sort_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    columns_json: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    owner_user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sharing: Mapped[str] = mapped_column(String(32), nullable=False, default="private")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CrmFormDef(Base):
    __tablename__ = "crm_form_defs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "object_type", name="uq_crm_form_defs_tenant_object"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("tenants.id"), nullable=False, index=True
    )
    object_type: Mapped[str] = mapped_column(String(32), nullable=False, default="contact")
    fields_json: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class TenantCrmSettings(Base):
    """Per-tenant CRM prefs (enrichment on/off, etc.)."""

    __tablename__ = "tenant_crm_settings"

    tenant_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("tenants.id"), primary_key=True
    )
    contact_enrichment_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    settings_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
