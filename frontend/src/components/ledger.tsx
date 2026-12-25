"use client";

import { ArrowLeftRight } from "lucide-react";
import { MOVEMENTS } from "@/lib/domain";
import { count, signed, when } from "@/lib/format";
import { useList } from "@/lib/hooks";
import type { Movement } from "@/lib/types";
import { type Column, DataTable } from "./data-table";
import { Empty, TextLink } from "./ui/surface";

/** Every change to stock, newest first, with the levels it led to. */
export function Ledger({ params, onPage, showProduct }: { params: Record<string, string | number>; onPage: (page: number) => void; showProduct?: boolean }) {
  const movements = useList<Movement>("/inventory/movements", params);
  const columns: Column<Movement>[] = [
    { header: "When", cell: (m) => <span className="whitespace-nowrap text-ink-2">{when(m.created_at)}</span> },
    ...(showProduct ? [{ header: "Product", cell: (m: Movement) => <><TextLink href={`/products/${m.product_id}`}>{m.product_name}</TextLink><span className="block font-mono text-xs text-ink-2">{m.sku}</span></> }] : []),
    { header: "What", cell: (m) => <><span className="block font-medium">{MOVEMENTS[m.movement_type]}</span><span className="text-xs text-ink-2">{m.reason}</span></> },
    { header: "Order", cell: (m) => m.order_id && <TextLink href={`/orders/${m.order_id}`} className="whitespace-nowrap font-mono text-[13px]">{m.order_reference}</TextLink> },
    { header: "Available", align: "right", cell: (m) => <><span className="block font-medium">{m.available_delta ? signed(m.available_delta) : "0"}</span><span className="text-xs text-ink-2">now {count(m.available_after)}</span></> },
    { header: "Reserved", align: "right", cell: (m) => <><span className="block font-medium">{m.reserved_delta ? signed(m.reserved_delta) : "0"}</span><span className="text-xs text-ink-2">now {count(m.reserved_after)}</span></> },
    { header: "By", wide: true, cell: (m) => m.actor_name },
  ];
  return <DataTable label="Stock ledger" query={movements} columns={columns} rowKey={(m) => m.id} onPage={onPage} empty={<Empty icon={ArrowLeftRight} title="No stock movements found" />} />;
}
