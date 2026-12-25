"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Truck } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { ActiveBadge, PaymentBadge, StatusBadge } from "@/components/badges";
import { CustomerDialog } from "@/components/customer-form";
import { DataTable } from "@/components/data-table";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Empty, Facts, Failed, PageHeader, Panel, Skeleton, TextLink } from "@/components/ui/surface";
import { api } from "@/lib/api";
import { CUSTOMER_TYPES } from "@/lib/domain";
import { customerRef, date, money, when } from "@/lib/format";
import { useList } from "@/lib/hooks";
import type { Address, Customer, OrderSummary } from "@/lib/types";

const lines = (a: Address | null) => (a ? <>{a.line1}<br />{a.city} {a.postal_code}</> : "Not set");

export default function CustomerPage() {
  const { id } = useParams<{ id: string }>();
  const client = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [page, setPage] = useState(1);
  const { data: customer, error, refetch } = useQuery({ queryKey: ["/customers", id], queryFn: () => api<Customer>(`/customers/${id}`) });
  const orders = useList<OrderSummary>("/orders", { customer_id: id, page, page_size: 10 });
  const setActive = useMutation({
    mutationFn: (is_active: boolean) => api<Customer>(`/customers/${id}`, { method: "PATCH", body: { is_active } }),
    onSuccess: (saved) => {
      client.setQueryData(["/customers", id], saved);
      client.invalidateQueries({ queryKey: ["/customers"] });
      toast.success(`${saved.company_name} ${saved.is_active ? "reactivated" : "deactivated"}`);
    },
  });
  if (error && !customer) return <Failed error={error} retry={() => refetch()} />;
  if (!customer) return <div className="space-y-4"><Skeleton className="h-10 w-72" /><Skeleton className="h-96" /></div>;
  return (
    <>
      <PageHeader title={customer.company_name} note={<span className="flex items-center gap-3"><span className="font-mono">{customerRef(customer.number)}</span><ActiveBadge active={customer.is_active} /></span>}>
        {customer.is_active ? (
          <ConfirmDialog danger title={`Deactivate ${customer.company_name}?`} description="No new orders can be placed for this customer. Existing orders continue, and you can reactivate the customer at any time." confirmLabel="Deactivate" onConfirm={() => setActive.mutateAsync(false)} trigger={(open) => <Button variant="quietDanger" onClick={open}>Deactivate</Button>} />
        ) : <Button variant="outline" busy={setActive.isPending} onClick={() => setActive.mutate(true)}>Reactivate</Button>}
        <Button variant="outline" onClick={() => setEditing(true)}><Pencil />Edit</Button>
        {customer.is_active && <Button asChild><Link href={`/orders/new?customer=${encodeURIComponent(customer.company_name)}`}><Plus />New order</Link></Button>}
      </PageHeader>
      <div className="grid items-start gap-4 lg:grid-cols-3">
        <Panel title="Details">
          <Facts items={[["Type", CUSTOMER_TYPES[customer.customer_type]], ["Contact", customer.contact_person], ["Email", <a key="e" className="text-accent hover:underline" href={`mailto:${customer.email}`}>{customer.email}</a>], ["Phone", customer.phone], ["Billing", lines(customer.billing_address)], ["Delivery", lines(customer.delivery_address)], ["Customer since", date(customer.created_at)], ["Last changed", when(customer.updated_at)]]} />
        </Panel>
        <Panel title="Order history" className="lg:col-span-2" bodyClassName="px-0 pb-0">
          <DataTable label="Order history" query={orders} rowKey={(o) => o.id} onPage={setPage}
            columns={[
              { header: "Order", cell: (o) => <TextLink href={`/orders/${o.id}`} className="whitespace-nowrap font-mono text-[13px]">{o.order_number}</TextLink> },
              { header: "Placed", cell: (o) => <span className="whitespace-nowrap text-ink-2">{when(o.created_at)}</span> },
              { header: "Status", cell: (o) => <StatusBadge status={o.status} /> },
              { header: "Payment", wide: true, cell: (o) => <PaymentBadge status={o.payment_status} /> },
              { header: "Total", align: "right", cell: (o) => money(o.total) },
            ]}
            empty={<Empty icon={Truck} title="No orders yet" />} />
        </Panel>
      </div>
      <CustomerDialog key={customer.updated_at} open={editing} onOpenChange={setEditing} customer={customer} />
    </>
  );
}
