import type { CustomerType, MovementType, OrderStatus, Role } from "./types";

/** Mirrors the backend rules, only to decide which buttons to show. The backend enforces them. */
export const ROUTE: OrderStatus[] = ["pending", "confirmed", "processing", "shipped", "delivered"];

export const STATUS_LABEL: Record<OrderStatus, string> = {
  pending: "Pending",
  confirmed: "Confirmed",
  processing: "Processing",
  shipped: "Shipped",
  delivered: "Delivered",
  cancelled: "Cancelled",
};

export const NEXT_STEP: Partial<Record<OrderStatus, { status: OrderStatus; label: string; roles: Role[] }>> = {
  pending: { status: "confirmed", label: "Confirm order", roles: ["admin", "sales"] },
  confirmed: { status: "processing", label: "Start processing", roles: ["admin", "warehouse"] },
  processing: { status: "shipped", label: "Mark as shipped", roles: ["admin", "warehouse"] },
  shipped: { status: "delivered", label: "Mark as delivered", roles: ["admin", "warehouse"] },
};

export const canCancel = (status: OrderStatus, role: Role) =>
  ["pending", "confirmed", "processing"].includes(status) && role !== "warehouse";

export const ROLE_LABEL: Record<Role, string> = {
  admin: "Administrator",
  sales: "Sales officer",
  warehouse: "Warehouse officer",
};

export const CUSTOMER_TYPES: Record<CustomerType, string> = {
  restaurant: "Restaurant",
  hotel: "Hotel",
  supermarket: "Supermarket",
  cafe: "Café",
  other: "Other",
};

export const MOVEMENTS: Record<MovementType, string> = {
  receipt: "Received",
  adjustment: "Adjusted",
  reservation: "Reserved",
  release: "Released",
  shipment: "Shipped",
};
