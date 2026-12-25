import csv
import io
from datetime import date
from enum import StrEnum
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from supplyflow_common.app import get_cache
from supplyflow_common.auth import Principal, Role, current_principal, require_roles
from supplyflow_common.cache import Cache
from supplyflow_common.errors import UnprocessableError

from .. import repositories as repo
from ..database import Session
from ..schemas import SalesReport, StatusCount
from ..services import REPORTS

router = APIRouter(prefix="/api/v1/reports", tags=["Reports"])
AnyUser = Annotated[Principal, Depends(current_principal)]
SalesUser = Annotated[Principal, Depends(require_roles(Role.ADMIN, Role.SALES))]
CacheDep = Annotated[Cache, Depends(get_cache)]


class DateRange:
    def __init__(self, date_from: date, date_to: date) -> None:
        if date_from > date_to or (date_to - date_from).days > 731:
            raise UnprocessableError("Choose a valid date range of two years or less.")
        self.start, self.end = date_from, date_to


Range = Annotated[DateRange, Depends()]


@router.get("/sales", response_model=SalesReport)
async def sales(request: Request, period: Range, session: Session, cache: CacheDep, _: SalesUser):
    """Revenue counts orders that were neither cancelled nor refunded. Days are UTC."""
    start, end = period.start, period.end

    async def load():
        return {
            "date_from": start,
            "date_to": end,
            "totals": await repo.sales_totals(session, start, end),
            "revenue_by_date": await repo.revenue_by_date(session, start, end),
            "orders_by_status": await repo.orders_by_status(session, start, end),
            "top_products": await repo.top_products(session, start, end, 10),
            "revenue_by_customer": await repo.revenue_by_customer(session, start, end, 10),
        }

    ttl = request.app.state.settings.report_cache_seconds
    return await cache.get_or_set(REPORTS, ["sales", start, end], ttl, load)


@router.get("/orders-by-status", response_model=list[StatusCount])
async def by_status(period: Range, session: Session, _: AnyUser):
    """Counts without money, so warehouse staff may see it too."""
    return await repo.orders_by_status(session, period.start, period.end)


class ExportKind(StrEnum):
    REVENUE = "revenue-by-date"
    PRODUCTS = "top-products"
    CUSTOMERS = "revenue-by-customer"


def _csv_safe(value: object) -> object:
    """Spreadsheets run cells that start with these characters as formulas."""
    text = str(value)
    return f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t", "\r") else value


@router.get("/sales/export")
async def export(kind: ExportKind, period: Range, session: Session, _: SalesUser):
    start, end = period.start, period.end
    if kind is ExportKind.REVENUE:
        rows, columns = await repo.revenue_by_date(session, start, end), ["day", "orders", "revenue"]
    elif kind is ExportKind.PRODUCTS:
        rows = await repo.top_products(session, start, end, 1000)
        columns = ["sku", "product_name", "units", "revenue"]
    else:
        rows = await repo.revenue_by_customer(session, start, end, 1000)
        columns = ["customer_name", "orders", "revenue"]
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(columns)
    writer.writerows([[_csv_safe(row[c]) for c in columns] for row in rows])
    filename = f"supplyflow-{kind.value}-{start}-to-{end}.csv"
    return Response(
        "\ufeff" + buffer.getvalue(),  # the BOM makes Excel read UTF-8 names correctly
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
