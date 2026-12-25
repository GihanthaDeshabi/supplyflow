"use client";

import { type QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Ban, RefreshCw } from "lucide-react";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { PaymentBadge } from "@/components/badges";
import { OrderRoute } from "@/components/route-line";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Field, Textarea } from "@/components/ui/form";
import { Facts, Failed, PageHeader, Panel, Skeleton, TextLink } from "@/components/ui/surface";
import { api } from "@/lib/api";
import { canCancel, NEXT_STEP, STATUS_LABEL } from "@/lib/domain";
import { count, money, when } from "@/lib/format";
import { useRole } from "@/lib/hooks";
import type { Order } from "@/lib/types";

function refreshAfterOrderChange(client: QueryClient, order: Order) {
  client.setQueryData(["/orders", order.id], order);
  for (const key of ["/orders", "/reports", "/inventory", "/inventory/low-stock"]) client.invalidateQueries({ queryKey: [key] });
}

export default function OrderPage() {
  const { id } = useParams<{ id: string }>();
  const role = useRole();
  const client = useQueryClient();
  const [reason, setReason] = useState("");
  const { data: order, error, refetch } = useQuery({
    queryKey: ["/orders", id],
    queryFn: () => api<Order>(`/orders/${id}`),
    // While inventory still has to confirm a change, look again until it has.
    refetchInterval: (q) => (q.state.data && !q.state.data.stock_synced ? 5000 : false),
  });

  const change = useMutation({
    mutationFn: ({ path, method, body }: { path: string; method: "PATCH" | "POST"; body: unknown; done: string }) =>
      api<Order>(`/orders/${id}/${path}`, { method, body }),
    onSuccess: (updated, { done }) => {
      refreshAfterOrderChange(client, updated);
      toast.success(done);
    },
    onError: () => refetch(), // someone else may have moved the order on
  });

  if (error && !order) return <Failed error={error} retry={() => refetch()} />;
  if (!order) return <div className="space-y-4"><Skeleton className="h-10 w-64" /><Skeleton className="h-36" /><Skeleton className="h-80" /></div>;

  const next = NEXT_STEP[order.status];
  const sells = role !== "warehouse";
  const payment = order.status === "cancelled" ? null : order.payment_status === "unpaid" ? "paid" : order.payment_status === "paid" ? "refunded" : null;
  const cancelNote = order.history.find((h) => h.to_status === "cancelled")?.note;

  return (
    <>
      <PageHeader title={<span className="font-mono tracking-tight">{order.order_number}</span>} note={`Placed ${when(order.created_at)} by ${order.created_by_name}`}>
        {canCancel(order.status, role) && (
          <ConfirmDialog
            title={`Cancel ${order.order_number}?`}
            description={`The reserved stock can be sold again${order.payment_status === "paid" ? " and the payment is recorded as refunded" : ""}. A cancelled order cannot be reopened.`}
            confirmLabel="Cancel order"
            danger
            disabled={reason.trim().length < 3}
            onConfirm={() => change.mutateAsync({ path: "cancel", method: "POST", body: { reason }, done: `${order.order_number} cancelled` })}
            trigger={(open) => <Button variant="quietDanger" onClick={open}><Ban />Cancel order</Button>}
          >
            <Field label="Reason" hint="Shown in the order history.">
              {(p) => <Textarea {...p} value={reason} maxLength={300} onChange={(e) => setReason(e.target.value)} />}
            </Field>
          </ConfirmDialog>
        )}
        {next?.roles.includes(role) && (
          <Button busy={change.isPending && change.variables?.path === "status"} onClick={() => change.mutate({ path: "status", method: "PATCH", body: { status: next.status }, done: `${order.order_number} is now ${STATUS_LABEL[next.status].toLowerCase()}` })}>
            {next.label}<ArrowRight />
          </Button>
        )}
      </PageHeader>

      <section aria-label="Route" className="on-navy rounded-lg bg-navy p-6 dark:ring-1 dark:ring-navy-line">
        <OrderRoute order={order} />
        {cancelNote && <p className="mt-5 border-t border-navy-line pt-4 text-sm text-navy-ink-2">Reason: {cancelNote}</p>}
      </section>
      {!order.stock_synced && (
        <p role="status" className="mt-4 flex items-center gap-2 rounded-md bg-warn-soft px-4 py-3 text-sm text-warn">
          <RefreshCw className="size-4 animate-spin" aria-hidden />
          The order is saved. Stock levels will catch up as soon as the inventory service answers.
        </p>
      )}

      <div className="mt-4 grid items-start gap-4 lg:grid-cols-3">
        <Panel title="Items" className="lg:col-span-2" bodyClassName="px-0 pb-5">
          <div className="overflow-x-auto">
            <table className="nums w-full text-sm">
              <thead><tr className="border-y bg-sunken text-left text-xs text-ink-2"><th className="h-9 px-5 font-medium">Product</th><th className="px-3 text-right font-medium">Price</th><th className="px-3 text-right font-medium">Quantity</th><th className="px-5 text-right font-medium">Total</th></tr></thead>
              <tbody>
                {order.items.map((i) => (
                  <tr key={i.product_id} className="border-b">
                    <td className="px-5 py-2.5"><TextLink href={`/products/${i.product_id}`} className="text-ink">{i.product_name}</TextLink><span className="block text-xs text-ink-2"><span className="font-mono">{i.sku}</span>, {i.unit}</span></td>
                    <td className="px-3 text-right">{money(i.unit_price)}</td>
                    <td className="px-3 text-right">{count(i.quantity)}</td>
                    <td className="px-5 text-right">{money(i.line_total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <dl className="nums ml-auto mt-4 grid w-64 grid-cols-2 gap-y-1.5 px-5 text-sm">
            <dt className="text-ink-2">Subtotal</dt><dd className="text-right">{money(order.subtotal)}</dd>
            <dt className="text-ink-2">Tax</dt><dd className="text-right">{money(order.tax)}</dd>
            <dt className="border-t pt-2 font-semibold">Total</dt><dd className="border-t pt-2 text-right font-semibold">{money(order.total)}</dd>
          </dl>
        </Panel>
        <div className="space-y-4">
          <Panel title="Delivery">
            <Facts items={[["Customer", sells ? <TextLink key="c" href={`/customers/${order.customer_id}`}>{order.customer_name}</TextLink> : order.customer_name], ["Address", order.delivery_address], ...(order.notes ? [["Notes", order.notes] as [string, string]] : [])]} />
          </Panel>
          <Panel title="Payment" note="For your records. SupplyFlow does not move money.">
            <div className="flex items-center justify-between">
              <PaymentBadge status={order.payment_status} />
              {sells && payment && (
                <ConfirmDialog
                  title={`Mark ${order.order_number} as ${payment}?`}
                  description={payment === "paid" ? `Records that ${money(order.total)} was received.` : "Refunded orders no longer count as revenue. This cannot be undone."}
                  confirmLabel={`Mark as ${payment}`}
                  onConfirm={() => change.mutateAsync({ path: "payment", method: "PATCH", body: { payment_status: payment }, done: `${order.order_number} marked as ${payment}` })}
                  trigger={(open) => <Button size="sm" variant="outline" onClick={open}>Mark as {payment}</Button>}
                />
              )}
            </div>
          </Panel>
        </div>
      </div>
    </>
  );
}
