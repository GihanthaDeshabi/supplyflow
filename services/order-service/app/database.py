"""Typed dependency for a request-scoped database session."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from supplyflow_common.app import get_session

Session = Annotated[AsyncSession, Depends(get_session)]
