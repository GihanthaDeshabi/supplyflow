"""Service-to-service endpoints. They need the internal token and are not routed publicly."""

from uuid import UUID

from fastapi import APIRouter, Depends

from supplyflow_common.auth import require_internal

from .. import repositories, services
from ..database import Session
from ..schemas import LookupIn, ProductOut, ReservationActionIn, ReservationIn, ReservationOut

router = APIRouter(prefix="/internal/v1", tags=["Internal"], dependencies=[Depends(require_internal)])


@router.post("/products/lookup", response_model=list[ProductOut])
async def lookup(body: LookupIn, session: Session):
    """Batch read, so pricing an order costs one call however many lines it has."""
    return await repositories.products_by_ids(session, body.product_ids)


@router.post("/reservations", response_model=ReservationOut)
async def reserve(body: ReservationIn, session: Session):
    return await services.reserve(session, body)


@router.post("/reservations/{order_id}/release", response_model=ReservationOut)
async def release(order_id: UUID, body: ReservationActionIn, session: Session):
    return await services.release(session, order_id, body)


@router.post("/reservations/{order_id}/commit", response_model=ReservationOut)
async def commit(order_id: UUID, body: ReservationActionIn, session: Session):
    return await services.commit(session, order_id, body)
