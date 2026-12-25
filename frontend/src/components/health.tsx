"use client";

import { useQueries } from "@tanstack/react-query";
import { CircleAlert, CircleCheck, TriangleAlert } from "lucide-react";
import { cn } from "@/lib/cn";
import type { Readiness } from "@/lib/types";
import { TextLink } from "./ui/surface";

export const SERVICES = [
  { key: "identity", name: "Identity & customers", port: 8001 },
  { key: "inventory", name: "Products & inventory", port: 8002 },
  { key: "orders", name: "Orders & reports", port: 8003 },
] as const;

export interface Probe {
  at: number;
  ms: number;
  state: Readiness["status"];
  report: Readiness | null;
}

/** A failed probe is a result, not an error, so it never throws. The time is measured here in the
 *  browser and includes the gateway. */
async function probe(key: string): Promise<Probe> {
  const start = performance.now();
  let report: Readiness | null = null;
  try {
    const response = await fetch(`/api/v1/health/${key}`, { cache: "no-store", signal: AbortSignal.timeout(5000) });
    const body = await response.json();
    if (body?.checks) report = body;
  } catch {
    // Unreachable: reported below as "unavailable".
  }
  return { at: Date.now(), ms: performance.now() - start, state: report?.status ?? "unavailable", report };
}

export function useHealth(interval = 30_000) {
  return useQueries({
    queries: SERVICES.map(({ key }) => ({ queryKey: ["health", key], queryFn: () => probe(key), refetchInterval: interval, staleTime: 0 })),
  });
}

export const HEALTH = {
  ok: { label: "Operational", icon: CircleCheck, className: "text-good" },
  degraded: { label: "Running without cache", icon: TriangleAlert, className: "text-warn" },
  unavailable: { label: "Not responding", icon: CircleAlert, className: "text-bad" },
};

export function HealthStrip({ detailed }: { detailed: boolean }) {
  const results = useHealth();
  return (
    <section aria-label="Service health" className="mt-4 flex flex-wrap items-center gap-x-8 gap-y-2 rounded-lg border bg-surface px-5 py-3 text-sm">
      {SERVICES.map((service, i) => {
        const result = results[i]?.data;
        const health = result && HEALTH[result.state];
        return (
          <p key={service.key} className="flex items-center gap-2">
            {health && <health.icon className={cn("size-4", health.className)} aria-hidden />}
            {service.name}
            <span className="nums text-xs text-ink-2">{!result ? "checking" : result.state === "unavailable" ? health!.label.toLowerCase() : `${Math.round(result.ms)} ms`}</span>
          </p>
        );
      })}
      {detailed && <TextLink href="/health" className="ml-auto text-[13px]">System health</TextLink>}
    </section>
  );
}
