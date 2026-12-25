"use client";

import { useQueryClient } from "@tanstack/react-query";
import {
  Activity, Bell, Boxes, ChartNoAxesCombined, ChevronRight, ClipboardList, Contact, LayoutDashboard, LogOut, type LucideIcon,
  Menu, Moon, PanelLeftClose, PanelLeftOpen, Search, Settings, ShoppingBasket, Sun, Truck,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useTheme } from "next-themes";
import { Dialog, DropdownMenu, Popover } from "radix-ui";
import { type ReactNode, useEffect, useState, useSyncExternalStore } from "react";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { ROLE_LABEL } from "@/lib/domain";
import { ago, plural } from "@/lib/format";
import { useList, useMe } from "@/lib/hooks";
import type { OrderSummary, Role, Stock } from "@/lib/types";
import { StockBadge } from "./badges";
import { Mark } from "./brand";
import { CommandPalette } from "./command-palette";
import { Failed } from "./ui/surface";

interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
  roles?: Role[];
}
const NAV: NavItem[][] = [
  [
    { href: "/", label: "Overview", icon: LayoutDashboard },
    { href: "/orders", label: "Orders", icon: Truck },
    { href: "/customers", label: "Customers", icon: Contact, roles: ["admin", "sales"] },
    { href: "/products", label: "Products", icon: ShoppingBasket },
    { href: "/inventory", label: "Inventory", icon: Boxes },
    { href: "/reports", label: "Reports", icon: ChartNoAxesCombined, roles: ["admin", "sales"] },
  ],
  [
    { href: "/audit", label: "Audit logs", icon: ClipboardList, roles: ["admin"] },
    { href: "/health", label: "System health", icon: Activity, roles: ["admin"] },
    { href: "/settings", label: "Settings", icon: Settings },
  ],
];

const COLLAPSE_KEY = "supplyflow:sidebar";
const listeners = new Set<() => void>();
const readCollapsed = () => localStorage.getItem(COLLAPSE_KEY) === "collapsed";
function useCollapsed(): [boolean, () => void] {
  const collapsed = useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    readCollapsed,
    () => false,
  );
  return [
    collapsed,
    () => {
      localStorage.setItem(COLLAPSE_KEY, readCollapsed() ? "open" : "collapsed");
      listeners.forEach((l) => l());
    },
  ];
}

function NavLinks({ role, compact, onNavigate }: { role: Role; compact?: boolean; onNavigate?: () => void }) {
  const pathname = usePathname();
  return (
    <nav aria-label="Main" className="flex-1 space-y-6 overflow-y-auto px-3 py-2">
      {NAV.map((group, g) => (
        <ul key={g} className="space-y-0.5">
          {group
            .filter((item) => !item.roles || item.roles.includes(role))
            .map(({ href, label, icon: Icon }) => {
              const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
              return (
                <li key={href}>
                  <Link
                    href={href}
                    onClick={onNavigate}
                    aria-current={active ? "page" : undefined}
                    title={compact ? label : undefined}
                    className={cn(
                      "flex h-9 items-center gap-3 rounded-md px-2.5 text-sm transition-colors",
                      active ? "bg-navy-2 font-medium text-navy-ink" : "text-navy-ink-2 hover:bg-navy-2/60 hover:text-navy-ink",
                    )}
                  >
                    <Icon className={cn("size-[18px] shrink-0", active && "text-signal")} aria-hidden />
                    <span className={cn(compact && "sr-only")}>{label}</span>
                  </Link>
                </li>
              );
            })}
        </ul>
      ))}
    </nav>
  );
}

function Brand({ compact }: { compact?: boolean }) {
  return (
    <Link href="/" className="flex h-16 shrink-0 items-center gap-3 px-4 text-navy-ink">
      <Mark />
      <span className={cn("font-semibold tracking-tight", compact && "sr-only")}>SupplyFlow</span>
    </Link>
  );
}

const TITLES: Record<string, string> = Object.fromEntries(NAV.flat().map((n) => [n.href.slice(1), n.label]));

function Breadcrumbs() {
  const [section = "", detail] = usePathname().split("/").filter(Boolean);
  return (
    <nav aria-label="Breadcrumb" className="hidden min-w-0 items-center gap-1.5 text-sm text-ink-2 md:flex">
      {section === "" ? (
        <span className="text-ink">Overview</span>
      ) : detail ? (
        <>
          <Link href={`/${section}`} className="rounded-sm hover:text-ink">{TITLES[section] ?? section}</Link>
          <ChevronRight className="size-3.5" aria-hidden />
          <span className="text-ink">{detail === "new" ? "New order" : "Details"}</span>
        </>
      ) : (
        <span className="text-ink">{TITLES[section] ?? section}</span>
      )}
    </nav>
  );
}

const iconButton = "grid size-9 place-items-center rounded-md text-ink-2 hover:bg-accent-soft hover:text-ink";

function Notifications() {
  const low = useList<Stock>("/inventory/low-stock", { page_size: 6 });
  const pending = useList<OrderSummary>("/orders", { status: "pending", sort: "created_at", order: "asc", page_size: 4 });
  const lowCount = low.data?.meta.total ?? 0;
  const pendingCount = pending.data?.meta.total ?? 0;
  const total = lowCount + pendingCount;
  return (
    <Popover.Root>
      <Popover.Trigger className={cn(iconButton, "relative")} aria-label={`Notifications: ${total} need attention`}>
        <Bell className="size-[18px]" />
        {total > 0 && (
          <span className="nums absolute right-0.5 top-0.5 grid h-4 min-w-4 place-items-center rounded-full bg-[#c62f30] px-1 text-[10px] font-semibold text-white">
            {total > 99 ? "99+" : total}
          </span>
        )}
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content align="end" sideOffset={8} className="z-50 max-h-[70dvh] w-[min(22rem,calc(100vw-2rem))] animate-in overflow-y-auto rounded-lg border bg-surface shadow-xl">
          <div className="flex items-center justify-between border-b px-4 py-3">
            <p className="text-sm font-semibold">{plural(lowCount, "product")} to reorder</p>
            <Popover.Close asChild><Link href="/inventory?sort=urgency" className="text-xs font-medium text-accent">Open inventory</Link></Popover.Close>
          </div>
          <ul>
            {low.data?.items.map((s) => (
              <li key={s.product_id}>
                <Popover.Close asChild>
                  <Link href={`/products/${s.product_id}`} className="flex items-center gap-3 px-4 py-2 text-sm hover:bg-sunken">
                    <span className="min-w-0 flex-1 truncate">{s.name}</span>
                    <StockBadge state={s.state} />
                  </Link>
                </Popover.Close>
              </li>
            ))}
          </ul>
          <div className="flex items-center justify-between border-y px-4 py-3">
            <p className="text-sm font-semibold">{plural(pendingCount, "order")} to confirm</p>
            <Popover.Close asChild><Link href="/orders?status=pending" className="text-xs font-medium text-accent">Open orders</Link></Popover.Close>
          </div>
          <ul className="pb-1">
            {pending.data?.items.map((o) => (
              <li key={o.id}>
                <Popover.Close asChild>
                  <Link href={`/orders/${o.id}`} className="flex items-baseline gap-3 px-4 py-2 text-sm hover:bg-sunken">
                    <span className="min-w-0 flex-1 truncate">{o.customer_name}</span>
                    <span className="text-xs text-ink-2">{ago(o.created_at)}</span>
                  </Link>
                </Popover.Close>
              </li>
            ))}
          </ul>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

export function useSignOut() {
  const client = useQueryClient();
  return async () => {
    await api("/auth/logout", { method: "POST" }).catch(() => undefined);
    client.clear();
    // A full page load on purpose: it drops everything the last user had in memory.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    window.location.assign("/login");
  };
}

export function Shell({ children }: { children: ReactNode }) {
  const me = useMe();
  const [collapsed, toggle] = useCollapsed();
  const [menu, setMenu] = useState(false);
  const [palette, setPalette] = useState(false);
  const { resolvedTheme, setTheme } = useTheme();
  const signOut = useSignOut();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() === "k" && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        setPalette((open) => !open);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  if (me.error && !me.data) return <main className="grid min-h-dvh place-items-center"><Failed error={me.error} retry={() => me.refetch()} /></main>;
  if (!me.data) return <main className="grid min-h-dvh place-items-center" aria-busy="true" aria-label="Loading"><Mark className="size-10 animate-pulse" /></main>;
  const user = me.data;

  return (
    <div className="flex min-h-dvh">
      <a href="#content" className="sr-only z-50 rounded bg-accent px-3 py-2 text-accent-ink focus:not-sr-only focus:fixed focus:left-3 focus:top-3">Skip to content</a>
      <aside className={cn("on-navy sticky top-0 hidden h-dvh shrink-0 flex-col bg-navy transition-[width] lg:flex", collapsed ? "w-16" : "w-58")}>
        <Brand compact={collapsed} />
        <NavLinks role={user.role} compact={collapsed} />
        <button type="button" onClick={toggle} className="m-3 flex h-9 items-center gap-3 rounded-md px-2.5 text-sm text-navy-ink-2 hover:bg-navy-2/60 hover:text-navy-ink">
          {collapsed ? <PanelLeftOpen className="size-[18px] shrink-0" /> : <PanelLeftClose className="size-[18px]" />}
          <span className={cn(collapsed && "sr-only")}>{collapsed ? "Expand sidebar" : "Collapse"}</span>
        </button>
      </aside>

      <Dialog.Root open={menu} onOpenChange={setMenu}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-40 bg-[#050d1c]/55 lg:hidden" />
          <Dialog.Content aria-describedby="" className="on-navy fixed inset-y-0 left-0 z-50 flex w-64 flex-col bg-navy outline-none lg:hidden">
            <Dialog.Title className="sr-only">Menu</Dialog.Title>
            <Brand />
            <NavLinks role={user.role} onNavigate={() => setMenu(false)} />
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center gap-2 border-b bg-surface px-4 lg:px-8">
          <button type="button" className={cn(iconButton, "lg:hidden")} aria-label="Open menu" onClick={() => setMenu(true)}>
            <Menu className="size-5" />
          </button>
          <Breadcrumbs />
          <button
            type="button"
            onClick={() => setPalette(true)}
            className="ml-auto flex h-9 items-center gap-2 rounded-md border bg-sunken px-3 text-sm text-ink-2 hover:border-line-strong md:w-64"
          >
            <Search className="size-4" aria-hidden />
            <span className="flex-1 text-left">Search</span>
            <kbd className="hidden rounded border bg-surface px-1.5 font-mono text-[11px] md:block">Ctrl K</kbd>
          </button>
          <Notifications />
          <button type="button" className={iconButton} aria-label="Switch between light and dark theme" onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}>
            <Moon className="size-[18px] dark:hidden" />
            <Sun className="hidden size-[18px] dark:block" />
          </button>
          <DropdownMenu.Root>
            <DropdownMenu.Trigger className="ml-1 grid size-9 place-items-center rounded-full bg-navy-2 text-xs font-semibold text-navy-ink" aria-label="Your account">
              {user.full_name.split(" ").map((n) => n[0]).slice(0, 2).join("")}
            </DropdownMenu.Trigger>
            <DropdownMenu.Portal>
              <DropdownMenu.Content align="end" sideOffset={8} className="z-50 w-60 animate-in rounded-lg border bg-surface p-1.5 text-sm shadow-xl">
                <div className="px-2.5 py-2">
                  <p className="font-medium">{user.full_name}</p>
                  <p className="truncate text-xs text-ink-2">{user.email}</p>
                  <p className="mt-1 text-xs text-ink-2">{ROLE_LABEL[user.role]}</p>
                </div>
                <DropdownMenu.Separator className="my-1 h-px bg-line" />
                <DropdownMenu.Item asChild>
                  <Link href="/settings" className="flex items-center gap-2.5 rounded px-2.5 py-2 outline-none data-highlighted:bg-accent-soft"><Settings className="size-4" />Settings</Link>
                </DropdownMenu.Item>
                <DropdownMenu.Item onSelect={signOut} className="flex items-center gap-2.5 rounded px-2.5 py-2 outline-none data-highlighted:bg-accent-soft">
                  <LogOut className="size-4" />Sign out
                </DropdownMenu.Item>
              </DropdownMenu.Content>
            </DropdownMenu.Portal>
          </DropdownMenu.Root>
        </header>
        <main id="content" className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 lg:px-8">{children}</main>
      </div>
      <CommandPalette open={palette} onOpenChange={setPalette} role={user.role} pages={NAV.flat().filter((n) => !n.roles || n.roles.includes(user.role))} />
    </div>
  );
}
