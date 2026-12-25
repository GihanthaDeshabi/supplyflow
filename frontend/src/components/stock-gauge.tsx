import { cn } from "@/lib/cn";
import type { Stock } from "@/lib/types";

type Props = Pick<Stock, "available_quantity" | "reserved_quantity" | "reorder_level">;

/** A shelf seen from the side: solid = can be sold, hatched = promised to orders,
 *  upright mark = reorder level. */
export function StockGauge({ stock, className }: { stock: Props; className?: string }) {
  const { available_quantity: available, reserved_quantity: reserved, reorder_level: reorder } = stock;
  const scale = Math.max(available + reserved, reorder * 2.5, 1);
  const percent = (n: number) => `${(n / scale) * 100}%`;
  return (
    <div
      role="img"
      aria-label={`${available} available, ${reserved} reserved, reorder at ${reorder}`}
      title={`${available} available · ${reserved} reserved · reorder at ${reorder}`}
      className={cn("relative h-2.5 rounded-sm bg-line", className)}
    >
      <div className="flex h-full gap-0.5 overflow-hidden rounded-sm">
        {available > 0 && (
          <span className={cn("h-full shrink-0", available <= reorder ? "bg-[var(--mark-warn)]" : "bg-[var(--series-1)]")} style={{ width: percent(available) }} />
        )}
        {reserved > 0 && <span className="hatched h-full" style={{ width: percent(reserved) }} />}
      </div>
      {reorder > 0 && <span aria-hidden className="absolute -inset-y-1 w-0.5 bg-ink" style={{ left: percent(reorder) }} />}
    </div>
  );
}

export function GaugeKey() {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2">
      <li className="flex items-center gap-1.5"><span className="h-2.5 w-4 rounded-sm bg-[var(--series-1)]" />Available</li>
      <li className="flex items-center gap-1.5"><span className="h-2.5 w-4 rounded-sm bg-[var(--mark-warn)]" />Available, below reorder level</li>
      <li className="flex items-center gap-1.5"><span className="hatched h-2.5 w-4 rounded-sm" />Reserved for orders</li>
      <li className="flex items-center gap-1.5"><span className="h-3.5 w-0.5 bg-ink" />Reorder level</li>
    </ul>
  );
}
