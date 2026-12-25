"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api, query } from "./api";
import type { Category, Page, Role, StockStats, User } from "./types";

export function useMe() {
  return useQuery({ queryKey: ["me"], queryFn: () => api<User>("/auth/me"), staleTime: 5 * 60_000 });
}

/** Inside the signed-in shell the user is always loaded. */
export function useRole(): Role {
  return useMe().data!.role;
}

export function useDebounced<T>(value: T, ms = 300): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(timer);
  }, [value, ms]);
  return settled;
}

/** List filters live in the URL: they survive reloads, the back button and sharing a link. */
export function useFilters<K extends string>(defaults: Record<K, string>) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const values = Object.fromEntries(
    Object.entries<string>(defaults).map(([k, v]) => [k, params.get(k) ?? v]),
  ) as Record<K, string>;
  const page = Math.max(1, Number(params.get("page")) || 1);

  const set = useCallback(
    (changes: Partial<Record<K | "page", string>>) => {
      const next = new URLSearchParams(window.location.search);
      if (!("page" in changes)) next.delete("page"); // a new filter starts at page one
      for (const [key, value] of Object.entries<string | undefined>(changes)) {
        if (value) next.set(key, value);
        else next.delete(key);
      }
      const text = next.toString();
      router.replace(text ? `${pathname}?${text}` : pathname, { scroll: false });
    },
    [router, pathname],
  );
  return { values, page, set };
}

export function useList<T>(path: string, params: Parameters<typeof query>[0], options: { enabled?: boolean } = {}) {
  return useQuery({
    queryKey: [path, params],
    queryFn: ({ signal }) => api<Page<T>>(`${path}${query(params)}`, { signal }),
    placeholderData: keepPreviousData, // keep the old rows on screen while the next page loads
    ...options,
  });
}

export function useCategories() {
  return useQuery({
    queryKey: ["/categories"],
    queryFn: () => api<Category[]>("/categories"),
    staleTime: 10 * 60_000,
  });
}

export function useStockStats() {
  return useQuery({ queryKey: ["/inventory", "stats"], queryFn: () => api<StockStats>("/inventory/stats") });
}
