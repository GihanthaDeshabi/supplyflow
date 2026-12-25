"""Business rules for users and customers."""

import logging
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from supplyflow_common.audit import record
from supplyflow_common.auth import Principal, Role
from supplyflow_common.cache import Cache
from supplyflow_common.errors import (
    ConflictError,
    NotFoundError,
    TooManyRequestsError,
    UnauthorizedError,
)

from . import repositories as repo
from .config import Settings
from .models import AuditLog, Customer, CustomerAddress, User
from .schemas import CustomerCreate, CustomerUpdate, UserCreate, UserUpdate
from .security import hash_password, verify_password

logger = logging.getLogger(__name__)


def to_principal(user: User) -> Principal:
    return Principal(id=user.id, email=user.email, name=user.full_name, role=Role(user.role))


async def authenticate(
    session: AsyncSession, cache: Cache, settings: Settings, email: str, password: str, ip: str
) -> User:
    pair_key, ip_key = f"login:{ip}:{email}", f"login:{ip}"
    if (
        await cache.count(pair_key) >= settings.login_max_failures
        or await cache.count(ip_key) >= settings.login_max_failures_per_ip
    ):
        raise TooManyRequestsError("Too many failed sign-ins. Wait a few minutes and try again.")

    user = await repo.get_user_by_email(session, email)
    valid = await verify_password(password, user.password_hash if user else None)
    if not user or not valid or not user.is_active:
        await cache.hit(pair_key, settings.login_window_seconds)
        await cache.hit(ip_key, settings.login_window_seconds)
        # Same message for every cause, so accounts cannot be discovered.
        raise UnauthorizedError("Email or password is incorrect.", code="invalid_credentials")

    await cache.clear(pair_key)
    record(
        session, AuditLog, to_principal(user), "auth.login", "user", user.id, f"{user.full_name} signed in"
    )
    await session.commit()
    return user


async def create_user(session: AsyncSession, data: UserCreate, actor: Principal) -> User:
    user = User(
        email=data.email,
        full_name=data.full_name,
        role=data.role.value,
        password_hash=await hash_password(data.password),
    )
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise ConflictError("A user with this email already exists.", code="email_taken") from exc
    record(
        session, AuditLog, actor, "user.created", "user", user.id, f"Added {user.full_name} as {user.role}"
    )
    await session.commit()
    return user


async def update_user(session: AsyncSession, user_id: UUID, data: UserUpdate, actor: Principal) -> User:
    admins = await repo.active_admin_ids_for_update(session)
    user = await session.get(User, user_id)
    if not user:
        raise NotFoundError("User not found.")
    changes = data.model_dump(exclude_unset=True, mode="json")
    loses_admin = changes.get("role", user.role) != "admin" or changes.get("is_active") is False
    if admins == [user.id] and loses_admin:
        raise ConflictError("This is the last active administrator.", code="last_admin")

    password = changes.pop("password", None)
    for field, value in changes.items():
        setattr(user, field, value)
    if password:
        user.password_hash = await hash_password(password)
    fields = sorted([*changes, *(["password"] if password else [])])
    record(
        session, AuditLog, actor, "user.updated", "user", user.id,
        f"Updated {user.full_name}", {"fields": fields},
    )  # fmt: skip
    await session.commit()
    await session.refresh(user)
    return user


async def get_customer(session: AsyncSession, customer_id: UUID) -> Customer:
    customer = await session.get(Customer, customer_id)
    if not customer:
        raise NotFoundError("Customer not found.")
    return customer


def _customer_conflict(exc: IntegrityError) -> ConflictError:
    return ConflictError("A customer with this email already exists.", code="email_taken")


async def create_customer(session: AsyncSession, data: CustomerCreate, actor: Principal) -> Customer:
    values = data.model_dump(mode="json", exclude={"billing_address", "delivery_address"})
    customer = Customer(
        **values,
        addresses=[
            CustomerAddress(kind="billing", **data.billing_address.model_dump()),
            CustomerAddress(kind="delivery", **data.delivery_address.model_dump()),
        ],
    )
    session.add(customer)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise _customer_conflict(exc) from exc
    record(
        session, AuditLog, actor, "customer.created", "customer", customer.id,
        f"Added customer {customer.company_name}",
    )  # fmt: skip
    await session.commit()
    await session.refresh(customer)
    return customer


async def update_customer(
    session: AsyncSession, customer_id: UUID, data: CustomerUpdate, actor: Principal
) -> Customer:
    customer = await get_customer(session, customer_id)
    changes = data.model_dump(exclude_unset=True, mode="json")
    before = {k: getattr(customer, k) for k in changes if not k.endswith("_address")}
    for field, value in changes.items():
        if field.endswith("_address"):
            kind = field.removesuffix("_address")
            address = customer.address(kind)
            if address is None:
                address = CustomerAddress(kind=kind)
                customer.addresses.append(address)
            for key, part in value.items():
                setattr(address, key, part)
        else:
            setattr(customer, field, value)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise _customer_conflict(exc) from exc

    action, verb = "customer.updated", "Updated"
    if changes.get("is_active") is False and before["is_active"]:
        action, verb = "customer.deactivated", "Deactivated"
    diff = {k: [v, changes[k]] for k, v in before.items() if v != changes[k]}
    record(
        session, AuditLog, actor, action, "customer", customer.id,
        f"{verb} customer {customer.company_name}", {"changes": diff},
    )  # fmt: skip
    await session.commit()
    await session.refresh(customer)
    return customer
