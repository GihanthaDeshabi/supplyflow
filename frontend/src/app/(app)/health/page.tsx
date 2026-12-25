"use client";

import { ExternalLink } from "lucide-react";
import { useEffect, useState } from "react";
import { HEALTH, type Probe, SERVICES, useHealth } from "@/components/health";
import { Button } from "@/components/ui/button";
import { Facts, PageHeader, Panel, Skeleton } from "@/components/ui/surface";
import { cn } from "@/lib/cn";

const KEEP = 40;

function Trace({ probes }: { probes: Probe[] }) {
  const max = Math.max(20, ...probes.map((p) => p.ms));
  return (
    <div className="flex h-14 items-end gap-0.5 border-b" role="img" aria-label={`Last ${probes.length} response times`}>
      {probes.map((p) => (
        <span
          key={p.at}
          title={`${new Date(p.at).toLocaleTimeString()}: ${p.state === "unavailable" ? "no answer" : `${Math.round(p.ms)} ms`}`}
          className={cn("max-w-2 flex-1 rounded-t-[3px]", p.state === "unavailable" ? "hatched opacity-60" : "bg-[var(--series-1)]")}
          style={{ height: p.state === "unavailable" ? "100%" : `${Math.max(6, (p.ms / max) * 100)}%` }}
        />
      ))}
    </div>
  );
}

export default function HealthPage() {
  const results = useHealth(5000);
  const [history, setHistory] = useState<Record<string, Probe[]>>({});
  const latest = results.map((r) => r.data);
  const stamp = latest.map((p) => p?.at ?? 0).join();

  useEffect(() => {
    // Collects the stream of probe results; the external system here is the polling timer.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setHistory((h) => {
      const next = { ...h };
      SERVICES.forEach(({ key }, i) => {
        const probe = latest[i];
        const list = next[key] ?? [];
        if (probe && list.at(-1)?.at !== probe.at) next[key] = [...list, probe].slice(-KEEP);
      });
      return next;
    });
    // `stamp` changes exactly when a new result arrives.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stamp]);

  return (
    <>
      <PageHeader title="System health" note="Measured from your browser through the gateway, every 5 seconds.">
        <Button variant="outline" onClick={() => results.forEach((r) => r.refetch())}>Check now</Button>
      </PageHeader>
      <div className="grid gap-4 lg:grid-cols-3">
        {SERVICES.map((service, i) => {
          const probe = latest[i];
          if (!probe) return <Skeleton key={service.key} className="h-80 rounded-lg" />;
          const health = HEALTH[probe.state];
          const checks = probe.report?.checks;
          return (
            <Panel key={service.key} title={service.name}>
              <p className={cn("flex items-center gap-2 text-sm font-medium", health.className)}><health.icon className="size-4" aria-hidden />{health.label}</p>
              <p className="mt-4 text-3xl font-semibold tracking-tight">{probe.state === "unavailable" ? "No answer" : `${Math.round(probe.ms)} ms`}</p>
              <p className="mb-4 text-xs text-ink-2">latest response time</p>
              <Trace probes={history[service.key] ?? [probe]} />
              <div className="mt-5">
                <Facts
                  items={[
                    ["Database", checks ? (checks.database.status === "up" ? `Up, ${checks.database.latency_ms} ms` : "Down") : "Unknown"],
                    ["Cache", checks ? (checks.cache.status === "up" ? (checks.cache.kind === "redis" ? "Redis, up" : "In-process, up") : "Down") : "Unknown"],
                    ["API docs", <a key="docs" className="inline-flex items-center gap-1 text-accent hover:underline" href={`http://localhost:${service.port}/docs`} target="_blank" rel="noreferrer">localhost:{service.port}/docs<ExternalLink className="size-3" /></a>],
                  ]}
                />
              </div>
            </Panel>
          );
        })}
      </div>
    </>
  );
}
