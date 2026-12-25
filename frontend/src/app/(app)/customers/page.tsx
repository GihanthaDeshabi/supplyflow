"use client";

import { Contact, Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ActiveBadge } from "@/components/badges";
import { CustomerDialog } from "@/components/customer-form";
import { type Column, DataTable } from "@/components/data-table";
import { Button } from "@/components/ui/button";
import { SearchBox, Select } from "@/components/ui/form";
import { Empty, PageHeader, TextLink } from "@/components/ui/surface";
import { CUSTOMER_TYPES } from "@/lib/domain";
import { customerRef, date } from "@/lib/format";
import { useFilters, useList } from "@/lib/hooks";
import type { Customer } from "@/lib/types";

const columns: Column<Customer>[] = [
  { header: "ID", sort: "number", wide: true, cell: (c) => <span className="font-mono text-[13px] text-ink-2">{customerRef(c.number)}</span> },
  { header: "Company", sort: "company_name", cell: (c) => <TextLink href={`/customers/${c.id}`}>{c.company_name}</TextLink> },
  { header: "Type", cell: (c) => CUSTOMER_TYPES[c.customer_type] },
  { header: "Contact", cell: (c) => <><span className="block whitespace-nowrap">{c.contact_person}</span><span className="text-xs text-ink-2">{c.email}</span></> },
  { header: "City", wide: true, cell: (c) => c.delivery_address?.city },
  { header: "Status", cell: (c) => <ActiveBadge active={c.is_active} /> },
  { header: "Since", sort: "created_at", wide: true, cell: (c) => <span className="text-ink-2">{date(c.created_at)}</span> },
];

export default function CustomersPage() {
  const router = useRouter();
  const [adding, setAdding] = useState(false);
  const { values, page, set } = useFilters({ search: "", customer_type: "", is_active: "", sort: "company_name", order: "asc" });
  const customers = useList<Customer>("/customers", { ...values, page, page_size: 15 });
  return (
    <>
      <PageHeader title="Customers"><Button onClick={() => setAdding(true)}><Plus />Add customer</Button></PageHeader>
      <div className="rounded-lg border bg-surface">
        <div className="flex flex-wrap gap-2 p-4">
          <SearchBox label="Search company, contact or email" className="min-w-56 flex-1" value={values.search} onChange={(search) => set({ search })} />
          <Select aria-label="Customer type" className="w-40" value={values.customer_type} onChange={(e) => set({ customer_type: e.target.value })}>
            <option value="">All types</option>
            {Object.entries(CUSTOMER_TYPES).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </Select>
          <Select aria-label="Status" className="w-36" value={values.is_active} onChange={(e) => set({ is_active: e.target.value })}>
            <option value="">Any status</option><option value="true">Active</option><option value="false">Inactive</option>
          </Select>
        </div>
        <DataTable label="Customers" query={customers} columns={columns} rowKey={(c) => c.id} sorting={{ sort: values.sort, order: values.order, set: (sort, order) => set({ sort, order }) }} onPage={(p) => set({ page: String(p) })}
          empty={<Empty icon={Contact} title={(values.search || values.customer_type || values.is_active) ? "No customers match" : "No customers yet"} hint={(values.search || values.customer_type || values.is_active) ? undefined : "Use Add customer to create the first one."} action={((values.search || values.customer_type || values.is_active)) && <Button size="sm" variant="outline" onClick={() => set({ search: "", customer_type: "", is_active: "" })}>Clear filters</Button>} />} />
      </div>
      <CustomerDialog open={adding} onOpenChange={setAdding} onSaved={(c) => router.push(`/customers/${c.id}`)} />
    </>
  );
}
