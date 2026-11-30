"""Workspace / data-isolation boundary (tenant)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # e.g. t_local
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    voice_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # premium_realtime | economy — existing tenants stay premium_realtime
    voice_engine: Mapped[str] = mapped_column(
        String(32), nullable=False, default="premium_realtime"
    )
    whatsapp_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # None = use platform WHATSAPP_AUTO_REPLY env; True/False = tenant override
    whatsapp_auto_reply: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    system_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    greeting: Mapped[str | None] = mapped_column(Text, nullable=True)
    transfer_target: Mapped[str | None] = mapped_column(String(32), nullable=True)
    crm_webhook_url: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # deferred: live DB may lag behind 0002 until an approved stamp/upgrade;
    # avoid selecting this column on every Tenant load.
    organization_id: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey("organizations.id", name="tenants_organization_id_fkey"),
        nullable=True,
        index=True,
        deferred=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
