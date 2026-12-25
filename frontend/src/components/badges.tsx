import { Ban, CheckCheck, CircleAlert, CircleCheck, CircleDashed, ClipboardCheck, PackageOpen, RotateCcw, TriangleAlert, Truck, type LucideIcon, Wallet } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/cn";
import { STATUS_LABEL } from "@/lib/domain";
import type { OrderStatus, PaymentStatus, StockState } from "@/lib/types";

type Tone = "neutral" | "accent" | "good" | "warn" | "bad";
const TONES: Record<Tone, string> = {
  neutral: "bg-sunken text-ink-2 ring-1 ring-inset ring-line",
  accent: "bg-accent-soft text-accent",
  good: "bg-good-soft text-good",
  warn: "bg-warn-soft text-warn",
  bad: "bg-bad-soft text-bad",
};

/** Always icon + word: the colour is never the only signal. */
export function Badge({ tone, icon: Icon, children }: { tone: Tone; icon?: LucideIcon; children: ReactNode }) {
  return (
    <span className={cn("inline-flex h-6 items-center gap-1.5 whitespace-nowrap rounded px-2 text-xs font-medium", TONES[tone])}>
      {Icon && <Icon className="size-3.5" aria-hidden />}
      {children}
    </span>
  );
}

export const STATUS_ICON: Record<OrderStatus, LucideIcon> = {
  pending: CircleDashed,
  confirmed: ClipboardCheck,
  processing: PackageOpen,
  shipped: Truck,
  delivered: CheckCheck,
  cancelled: Ban,
};
const STATUS_TONE: Record<OrderStatus, Tone> = {
  pending: "warn",
  confirmed: "accent",
  processing: "accent",
  shipped: "accent",
  delivered: "good",
  cancelled: "neutral",
};

export function StatusBadge({ status }: { status: OrderStatus }) {
  return (
    <Badge tone={STATUS_TONE[status]} icon={STATUS_ICON[status]}>
      {STATUS_LABEL[status]}
    </Badge>
  );
}

const PAYMENT: Record<PaymentStatus, [Tone, LucideIcon, string]> = {
  unpaid: ["neutral", Wallet, "Unpaid"],
  paid: ["good", CircleCheck, "Paid"],
  refunded: ["neutral", RotateCcw, "Refunded"],
};
export function PaymentBadge({ status }: { status: PaymentStatus }) {
  const [tone, icon, label] = PAYMENT[status];
  return <Badge tone={tone} icon={icon}>{label}</Badge>;
}

const STOCK: Record<StockState, [Tone, LucideIcon, string]> = {
  ok: ["good", CircleCheck, "In stock"],
  low: ["warn", TriangleAlert, "Low"],
  out: ["bad", CircleAlert, "Out of stock"],
};
export function StockBadge({ state }: { state: StockState }) {
  const [tone, icon, label] = STOCK[state];
  return <Badge tone={tone} icon={icon}>{label}</Badge>;
}

export function ActiveBadge({ active }: { active: boolean }) {
  return active ? <Badge tone="good" icon={CircleCheck}>Active</Badge> : <Badge tone="neutral" icon={Ban}>Inactive</Badge>;
}
