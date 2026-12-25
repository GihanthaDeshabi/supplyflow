"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { count } from "@/lib/format";
import type { Stock } from "@/lib/types";
import { StockGauge } from "./stock-gauge";
import { Button } from "./ui/button";
import { Dialog } from "./ui/dialog";
import { Field, Input } from "./ui/form";

const KINDS = {
  receive: { label: "Receive", reason: "Supplier delivery" },
  remove: { label: "Remove", reason: "Damaged in storage" },
  reorder: { label: "Reorder level", reason: "" },
} as const;
type Kind = keyof typeof KINDS;

function StockForm({ stock, onDone }: { stock: Stock; onDone: () => void }) {
  const client = useQueryClient();
  const [kind, setKind] = useState<Kind>("receive");
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState<string>(KINDS.receive.reason);
  const n = /^\d{1,6}$/.test(amount) ? Number(amount) : null;
  const after = {
    ...stock,
    available_quantity: stock.available_quantity + (n ?? 0) * (kind === "receive" ? 1 : kind === "remove" ? -1 : 0),
    reorder_level: kind === "reorder" ? (n ?? stock.reorder_level) : stock.reorder_level,
  };
  const problem = after.available_quantity < 0 ? `Only ${count(stock.available_quantity)} units are available. Reserved units belong to orders.` : undefined;
  const ready = n !== null && (kind === "reorder" || (n > 0 && reason.trim().length >= 3)) && !problem;

  const save = useMutation({
    mutationFn: () =>
      kind === "reorder"
        ? api<Stock>(`/inventory/${stock.product_id}`, { method: "PATCH", body: { reorder_level: n } })
        : api<Stock>("/inventory/adjustments", { method: "POST", body: { product_id: stock.product_id, kind: kind === "receive" ? "receipt" : "adjustment", quantity: kind === "receive" ? n : -n!, reason } }),
    onSuccess: (saved) => {
      for (const key of ["/inventory", "/inventory/low-stock", "/inventory/movements"]) client.invalidateQueries({ queryKey: [key] });
      toast.success(kind === "reorder" ? `Reorder level is now ${count(saved.reorder_level)}` : `${saved.name}: ${count(saved.available_quantity)} available`);
      onDone();
    },
  });
  return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (ready) save.mutate(); }}>
      <div role="group" aria-label="What changed" className="grid grid-cols-3 rounded-md border p-0.5">
        {(Object.keys(KINDS) as Kind[]).map((k) => (
          <button key={k} type="button" aria-pressed={kind === k} onClick={() => { setKind(k); setReason(KINDS[k].reason); }} className={cn("h-8 rounded text-[13px]", kind === k ? "bg-accent-soft font-medium text-accent" : "text-ink-2")}>{KINDS[k].label}</button>
        ))}
      </div>
      <Field label={kind === "reorder" ? "Alert when available stock falls to" : "Units"} error={problem}>
        {(p) => <Input {...p} autoFocus inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value.replace(/\D/g, "").slice(0, 6))} />}
      </Field>
      {kind !== "reorder" && <Field label="Reason" hint="Kept in the stock ledger.">{(p) => <Input {...p} value={reason} maxLength={200} onChange={(e) => setReason(e.target.value)} />}</Field>}
      <div className="rounded-md bg-sunken p-4">
        <p className="nums mb-3 flex items-center gap-2 text-sm">Available <span className="font-medium">{count(stock.available_quantity)}</span><ArrowRight className="size-3.5 text-ink-2" aria-label="becomes" /><span className="font-semibold">{problem ? "not possible" : count(after.available_quantity)}</span></p>
        <StockGauge stock={problem ? stock : after} />
      </div>
      <Button type="submit" className="w-full" disabled={!ready} busy={save.isPending}>{kind === "receive" ? "Receive stock" : kind === "remove" ? "Remove stock" : "Save reorder level"}</Button>
    </form>
  );
}

export function StockDialog({ stock, onClose }: { stock: Stock | null; onClose: () => void }) {
  return (
    <Dialog open={Boolean(stock)} onOpenChange={(open) => !open && onClose()} title={stock ? stock.name : "Stock"} description={stock ? `${stock.sku}, ${stock.unit}` : undefined}>
      {stock && <StockForm stock={stock} onDone={onClose} />}
    </Dialog>
  );
}
