export type Role = "admin" | "sales" | "warehouse";
export type OrderStatus = "pending" | "confirmed" | "processing" | "shipped" | "delivered" | "cancelled";
export type PaymentStatus = "unpaid" | "paid" | "refunded";
export type CustomerType = "restaurant" | "hotel" | "supermarket" | "cafe" | "other";
export type StockState = "ok" | "low" | "out";
export type MovementType = "receipt" | "adjustment" | "reservation" | "release" | "shipment";

/** Money arrives as a decimal string so no precision is lost in transit. */
export type Money = string;

export interface Page<T> {
  items: T[];
  meta: { page: number; page_size: number; total: number; total_pages: number };
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  created_at: string;
}

export interface Address {
  line1: string;
  city: string;
  postal_code: string;
}

export interface Customer {
  id: string;
  number: number;
  company_name: string;
  contact_person: string;
  email: string;
  phone: string;
  customer_type: CustomerType;
  is_active: boolean;
  billing_address: Address | null;
  delivery_address: Address | null;
  created_at: string;
  updated_at: string;
}

export interface Category {
  id: string;
  name: string;
  slug: string;
}

export interface Product {
  id: string;
  sku: string;
  name: string;
  description: string;
  category: Category;
  unit_price: Money;
  unit: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface Stock {
  product_id: string;
  sku: string;
  name: string;
  unit: string;
  unit_price: Money;
  is_active: boolean;
  category: Category;
  available_quantity: number;
  reserved_quantity: number;
  on_hand_quantity: number;
  reorder_level: number;
  state: StockState;
  updated_at: string;
}

export interface StockStats {
  products: number;
  low: number;
  out: number;
  units_available: number;
  units_reserved: number;
  stock_value: Money;
}

export interface Movement {
  id: string;
  product_id: string;
  sku: string;
  product_name: string;
  movement_type: MovementType;
  available_delta: number;
  reserved_delta: number;
  available_after: number;
  reserved_after: number;
  reason: string;
  order_id: string | null;
  order_reference: string | null;
  actor_name: string;
  created_at: string;
}

export interface MovementDay {
  day: string;
  received: number;
  adjusted: number;
  shipped: number;
}

export interface OrderSummary {
  id: string;
  order_number: string;
  customer_id: string;
  customer_name: string;
  status: OrderStatus;
  payment_status: PaymentStatus;
  total: Money;
  item_count: number;
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

export interface OrderItem {
  product_id: string;
  sku: string;
  product_name: string;
  unit: string;
  unit_price: Money;
  quantity: number;
  line_total: Money;
}

export interface StatusChange {
  from_status: OrderStatus | null;
  to_status: OrderStatus;
  note: string;
  actor_name: string;
  created_at: string;
}

export interface Order extends OrderSummary {
  delivery_address: string;
  subtotal: Money;
  tax: Money;
  notes: string;
  items: OrderItem[];
  history: StatusChange[];
  stock_synced: boolean;
}

export interface StatusCount {
  status: OrderStatus;
  orders: number;
}

export interface SalesReport {
  date_from: string;
  date_to: string;
  totals: {
    revenue: Money;
    orders: number;
    average_order: Money;
    previous_revenue: Money;
    previous_orders: number;
  };
  revenue_by_date: { day: string; revenue: Money; orders: number }[];
  orders_by_status: StatusCount[];
  top_products: { product_id: string; sku: string; product_name: string; units: number; revenue: Money }[];
  revenue_by_customer: { customer_id: string; customer_name: string; orders: number; revenue: Money }[];
}

export interface AuditLog {
  id: string;
  created_at: string;
  actor_name: string;
  action: string;
  entity_type: string;
  entity_id: string;
  summary: string;
  details: Record<string, unknown>;
  request_id: string;
}

export interface Readiness {
  status: "ok" | "degraded" | "unavailable";
  service: string;
  checks: {
    database: { status: "up" | "down"; latency_ms: number };
    cache: { status: "up" | "down"; kind: string };
  };
}
