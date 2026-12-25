"use client";

import type { UseQueryResult } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, ChevronsUpDown } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/cn";
import { count } from "@/lib/format";
import type { Page } from "@/lib/types";
import { Button } from "./ui/button";
import { Failed, Skeleton } from "./ui/surface";

export interface Column<T> {
  header: string;
  cell: (row: T) => ReactNode;
  sort?: string;
  align?: "right";
  /** Hide on narrow screens; the detail page still shows it. */
  wide?: boolean;
  className?: string;
}

export interface Sorting {
  sort: string;
  order: string;
  set: (sort: string, order: string) => void;
}

export function DataTable<T>({
  query,
  columns,
  rowKey,
  empty,
  sorting,
  onPage,
  label,
}: {
  query: UseQueryResult<Page<T>>;
  columns: Column<T>[];
  rowKey: (row: T) => string;
  empty: ReactNode;
  sorting?: Sorting;
  onPage?: (page: number) => void;
  label: string;
}) {
  const { data, error, isPlaceholderData } = query;
  if (error && !data) return <Failed error={error} retry={() => query.refetch()} />;
  if (data && data.items.length === 0) return empty;
  const cellClass = (c: Column<T>) =>
    cn("px-5", c.align === "right" && "nums text-right", c.wide && "hidden lg:table-cell", c.className);
  return (
    <div aria-busy={!data || isPlaceholderData}>
      <div className="overflow-x-auto">
        <table className={cn("w-full text-sm transition-opacity", isPlaceholderData && "opacity-60")} aria-label={label}>
          <thead>
            <tr className="border-y bg-sunken text-left text-xs text-ink-2">
              {columns.map((c) => {
                const active = sorting && c.sort === sorting.sort;
                const Icon = !active ? ChevronsUpDown : sorting.order === "asc" ? ArrowUp : ArrowDown;
                return (
                  <th
                    key={c.header}
                    scope="col"
                    aria-sort={active ? (sorting.order === "asc" ? "ascending" : "descending") : undefined}
                    className={cn("h-9 whitespace-nowrap font-medium", cellClass(c))}
                  >
                    {c.sort && sorting ? (
                      <button
                        type="button"
                        className={cn("inline-flex items-center gap-1 rounded-sm hover:text-ink", active && "text-ink")}
                        onClick={() => sorting.set(c.sort!, active && sorting.order === "asc" ? "desc" : "asc")}
                      >
                        {c.header}
                        <Icon className="size-3" aria-hidden />
                      </button>
                    ) : (
                      c.header
                    )}
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {data
              ? data.items.map((row) => (
                  <tr key={rowKey(row)} className="border-b last:border-0 hover:bg-sunken">
                    {columns.map((c) => (
                      <td key={c.header} className={cn("h-13 py-2", cellClass(c))}>
                        {c.cell(row)}
                      </td>
                    ))}
                  </tr>
                ))
              : Array.from({ length: 8 }, (_, i) => (
                  <tr key={i} className="border-b last:border-0">
                    {columns.map((c) => (
                      <td key={c.header} className={cn("h-13", cellClass(c))}>
                        <Skeleton className="h-4 w-full max-w-32" />
                      </td>
                    ))}
                  </tr>
                ))}
          </tbody>
        </table>
      </div>
      {data && onPage && <Pager meta={data.meta} onPage={onPage} />}
    </div>
  );
}

export function Pager({ meta, onPage }: { meta: Page<unknown>["meta"]; onPage: (page: number) => void }) {
  const first = (meta.page - 1) * meta.page_size + 1;
  return (
    <nav aria-label="Pages" className="flex items-center gap-2 border-t px-5 py-3 text-xs text-ink-2">
      <p className="nums flex-1">
        {count(first)} to {count(Math.min(meta.total, first + meta.page_size - 1))} of {count(meta.total)}
      </p>
      <Button variant="outline" size="icon" className="size-8" aria-label="Previous page" disabled={meta.page <= 1} onClick={() => onPage(meta.page - 1)}>
        <ChevronLeft />
      </Button>
      <Button variant="outline" size="icon" className="size-8" aria-label="Next page" disabled={meta.page >= meta.total_pages} onClick={() => onPage(meta.page + 1)}>
        <ChevronRight />
      </Button>
    </nav>
  );
}
