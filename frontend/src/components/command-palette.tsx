"use client";

import { Command } from "cmdk";
import { Contact, type LucideIcon, Plus, Search, ShoppingBasket, Truck } from "lucide-react";
import { useRouter } from "next/navigation";
import { Dialog } from "radix-ui";
import { type ReactNode, useState } from "react";
import { money } from "@/lib/format";
import { useDebounced, useList } from "@/lib/hooks";
import type { Customer, OrderSummary, Product, Role } from "@/lib/types";

const item = "flex h-10 cursor-pointer items-center gap-3 rounded-md px-3 text-sm data-[selected=true]:bg-accent-soft";

function Group({ heading, children }: { heading: string; children: ReactNode }) {
  return (
    <Command.Group heading={heading} className="[&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:pb-1 [&_[cmdk-group-heading]]:pt-3 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:text-ink-2">
      {children}
    </Command.Group>
  );
}

/** One search box for pages, orders, customers and products. The servers do the matching. */
export function CommandPalette({
  open,
  onOpenChange,
  role,
  pages,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  role: Role;
  pages: { href: string; label: string; icon: LucideIcon }[];
}) {
  const router = useRouter();
  const [text, setText] = useState("");
  const search = useDebounced(text.trim(), 200);
  const enabled = open && search.length >= 2;
  const orders = useList<OrderSummary>("/orders", { search, page_size: 5 }, { enabled });
  const customers = useList<Customer>("/customers", { search, page_size: 5 }, { enabled: enabled && role !== "warehouse" });
  const products = useList<Product>("/products", { search, page_size: 5 }, { enabled });
  const searching = enabled && (orders.isFetching || products.isFetching || customers.isFetching);

  function go(href: string) {
    onOpenChange(false);
    setText("");
    router.push(href);
  }
  const matching = pages.filter((p) => p.label.toLowerCase().includes(text.trim().toLowerCase()));

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-[#050d1c]/55" />
        <Dialog.Content aria-describedby="" className="fixed left-1/2 top-[12vh] z-50 w-[calc(100%-2rem)] max-w-xl -translate-x-1/2 animate-in overflow-hidden rounded-lg border bg-surface shadow-2xl outline-none">
          <Dialog.Title className="sr-only">Search SupplyFlow</Dialog.Title>
          <Command shouldFilter={false} label="Search SupplyFlow">
            <div className="flex items-center gap-3 border-b px-4">
              <Search className="size-4 text-ink-2" aria-hidden />
              <Command.Input value={text} onValueChange={setText} placeholder="Order number, customer, product or SKU" className="h-13 flex-1 bg-transparent text-sm outline-none placeholder:text-ink-2" />
            </div>
            <Command.List className="max-h-[55vh] overflow-y-auto p-2">
              <Command.Empty className="px-3 py-8 text-center text-sm text-ink-2">
                {searching ? "Searching…" : `Nothing matches “${text}”. Try an order number such as SF-10042.`}
              </Command.Empty>
              {role !== "warehouse" && !text && (
                <Group heading="Actions">
                  <Command.Item className={item} value="new-order" onSelect={() => go("/orders/new")}><Plus className="size-4 text-ink-2" />Create an order</Command.Item>
                </Group>
              )}
              {matching.length > 0 && (
                <Group heading="Pages">
                  {matching.map(({ href, label, icon: Icon }) => (
                    <Command.Item key={href} className={item} value={`page-${href}`} onSelect={() => go(href)}><Icon className="size-4 text-ink-2" />{label}</Command.Item>
                  ))}
                </Group>
              )}
              {enabled && Boolean(orders.data?.items.length) && (
                <Group heading="Orders">
                  {orders.data!.items.map((o) => (
                    <Command.Item key={o.id} className={item} value={o.id} onSelect={() => go(`/orders/${o.id}`)}>
                      <Truck className="size-4 text-ink-2" />
                      <span className="whitespace-nowrap font-mono text-[13px]">{o.order_number}</span>
                      <span className="min-w-0 flex-1 truncate text-ink-2">{o.customer_name}</span>
                      <span className="nums">{money(o.total)}</span>
                    </Command.Item>
                  ))}
                </Group>
              )}
              {enabled && role !== "warehouse" && Boolean(customers.data?.items.length) && (
                <Group heading="Customers">
                  {customers.data!.items.map((c) => (
                    <Command.Item key={c.id} className={item} value={c.id} onSelect={() => go(`/customers/${c.id}`)}>
                      <Contact className="size-4 text-ink-2" />
                      <span className="min-w-0 flex-1 truncate">{c.company_name}</span>
                      <span className="text-ink-2">{c.contact_person}</span>
                    </Command.Item>
                  ))}
                </Group>
              )}
              {enabled && Boolean(products.data?.items.length) && (
                <Group heading="Products">
                  {products.data!.items.map((p) => (
                    <Command.Item key={p.id} className={item} value={p.id} onSelect={() => go(`/products/${p.id}`)}>
                      <ShoppingBasket className="size-4 text-ink-2" />
                      <span className="min-w-0 flex-1 truncate">{p.name}</span>
                      <span className="font-mono text-[13px] text-ink-2">{p.sku}</span>
                    </Command.Item>
                  ))}
                </Group>
              )}
            </Command.List>
          </Command>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
