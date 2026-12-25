"use client";

import { Check } from "lucide-react";
import Link from "next/link";
import { cn } from "@/lib/cn";
import { ROUTE, STATUS_LABEL } from "@/lib/domain";
import { count, when } from "@/lib/format";
import type { Order, StatusCount } from "@/lib/types";
import { STATUS_ICON } from "./badges";

/** The order's journey as a line with stops: filled up to where it is now. */
export function OrderRoute({ order }: { order: Order }) {
  const cancelled = order.status === "cancelled";
  const reached = new Map(order.history.map((h) => [h.to_status, h]));
  const stops = cancelled ? [...ROUTE.filter((s) => reached.has(s)), "cancelled" as const] : ROUTE;
  const current = stops.indexOf(order.status);
  return (
    <ol aria-label="Order progress" className="flex flex-col sm:flex-row">
      {stops.map((status, i) => {
        const step = reached.get(status);
        const done = i <= current;
        const Icon = i < current ? Check : STATUS_ICON[status];
        return (
          <li key={status} aria-current={i === current ? "step" : undefined} className="relative flex flex-1 gap-3 pb-6 last:pb-0 sm:flex-col sm:gap-2 sm:pb-0">
            {i < stops.length - 1 && (
              <span
                aria-hidden
                className={cn(
                  "absolute bottom-0 left-[15px] top-8 w-[3px] sm:bottom-auto sm:left-8 sm:right-0 sm:top-[15px] sm:h-[3px] sm:w-auto",
                  i < current ? "bg-signal" : "bg-navy-line",
                )}
              />
            )}
            <span
              className={cn(
                "relative grid size-8 shrink-0 place-items-center rounded-full border-[3px]",
                done ? "border-signal bg-signal text-navy" : "border-navy-line bg-navy text-navy-ink-2",
                i === current && "bg-navy text-signal ring-4 ring-signal/25",
                cancelled && status === "cancelled" && "border-[#ff8f88] text-[#ff8f88] ring-[#ff8f88]/25",
              )}
            >
              <Icon className="size-4" aria-hidden />
            </span>
            <div className="sm:pr-3">
              <p className={cn("text-sm font-medium", done ? "text-navy-ink" : "text-navy-ink-2")}>{STATUS_LABEL[status]}</p>
              <p className="text-xs text-navy-ink-2">
                {step ? (
                  <>
                    {when(step.created_at)}
                    <br />
                    {step.actor_name}
                  </>
                ) : (
                  "Not yet"
                )}
              </p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

/** Every open order on one line. The track is thicker where more orders are waiting. */
export function FlowMap({ counts, days }: { counts: StatusCount[]; days: string }) {
  const by = Object.fromEntries(counts.map((c) => [c.status, c.orders]));
  const open = ROUTE.slice(0, 4);
  const max = Math.max(1, ...open.map((s) => by[s] ?? 0));
  return (
    <div className="grid grid-cols-1 gap-x-0 gap-y-4 sm:grid-cols-5">
      {ROUTE.map((status, i) => {
        const orders = by[status] ?? 0;
        const Icon = STATUS_ICON[status];
        const width = i === 4 ? 0 : 3 + Math.round((orders / max) * 9);
        return (
          <Link
            key={status}
            href={`/orders?status=${status}`}
            aria-label={`${STATUS_LABEL[status]}: ${orders} orders`}
            className="group relative flex items-center gap-4 rounded-md sm:block"
          >
            <span className="relative flex h-10 items-center sm:w-full">
              {i < 4 && (
                <span
                  aria-hidden
                  className="absolute -right-5 left-5 hidden bg-signal/45 transition-colors group-hover:bg-signal/70 sm:block"
                  style={{ height: width }}
                />
              )}
              <span className="relative z-10 grid size-10 place-items-center rounded-full border-[3px] border-signal bg-navy text-signal transition-colors group-hover:bg-signal group-hover:text-navy">
                <Icon className="size-[18px]" aria-hidden />
              </span>
            </span>
            <span className="sm:mt-3 sm:block">
              <span className="block text-3xl font-semibold tracking-tight">{count(orders)}</span>
              <span className="block text-sm text-navy-ink">{STATUS_LABEL[status]}</span>
              <span className="block text-xs text-navy-ink-2">{i === 4 ? days : "right now"}</span>
            </span>
          </Link>
        );
      })}
    </div>
  );
}
