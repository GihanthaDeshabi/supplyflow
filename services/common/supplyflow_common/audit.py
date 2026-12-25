"""Audit trail. Each service keeps its own table and writes it in the SAME transaction as the
business change, so a change can never be committed without its audit record."""

from datetime import date, datetime, timedelta
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Index, String, func, or_, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from .auth import Principal, Role, require_roles
from .context import request_id_var
from .db import UUIDPrimaryKey
from .pagination import Page, PageParams, like, page_params, paginate


class AuditLogMixin(UUIDPrimaryKey):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_created_at", "created_at"),)

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    actor_id: Mapped[UUID | None]
    actor_name: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(60))
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str] = mapped_column(String(64))
    summary: Mapped[str] = mapped_column(String(300))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    request_id: Mapped[str] = mapped_column(String(64), default="-")


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    actor_name: str
    action: str
    entity_type: str
    entity_id: str
    summary: str
    details: dict[str, Any]
    request_id: str


def record(
    session: AsyncSession,
    model: type,
    actor: Principal | None,
    action: str,
    entity_type: str,
    entity_id: Any,
    summary: str,
    details: dict[str, Any] | None = None,
) -> None:
    session.add(
        model(
            actor_id=actor.id if actor else None,
            actor_name=actor.name if actor else "System",
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id),
            summary=summary[:300],
            details=details or {},
            request_id=request_id_var.get(),
        )
    )


def audit_router(model: type, get_session, path: str) -> APIRouter:
    router = APIRouter(prefix="/api/v1/audit", tags=["Audit"])

    @router.get(f"/{path}", response_model=Page[AuditLogOut])
    async def list_audit_logs(
        page: Annotated[PageParams, Depends(page_params)],
        session: Annotated[AsyncSession, Depends(get_session)],
        _: Annotated[Principal, Depends(require_roles(Role.ADMIN))],
        search: Annotated[str | None, Query(max_length=100)] = None,
        action: Annotated[str | None, Query(max_length=60)] = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ):
        stmt = select(model).order_by(model.created_at.desc(), model.id)
        if search:
            stmt = stmt.where(or_(model.summary.ilike(like(search)), model.actor_name.ilike(like(search))))
        if action:
            stmt = stmt.where(model.action == action)
        if date_from:
            stmt = stmt.where(model.created_at >= date_from)
        if date_to:
            stmt = stmt.where(model.created_at < date_to + timedelta(days=1))
        items, meta = await paginate(session, stmt, page)
        return {"items": items, "meta": meta}

    return router
