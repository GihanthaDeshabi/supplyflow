import type { Metadata } from "next";
import { Suspense } from "react";
import { Mark } from "@/components/brand";
import { NetworkMap } from "@/components/network-map";
import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <main className="grid min-h-dvh lg:grid-cols-[1.15fr_1fr]">
      <section className="on-navy flex flex-col bg-[#0b1b36] px-6 py-6 text-navy-ink lg:p-12">
        <div className="flex items-center gap-3">
          <Mark />
          <span className="text-lg font-semibold tracking-tight">SupplyFlow</span>
        </div>
        <div className="my-auto hidden lg:block">
          <NetworkMap className="w-full max-w-2xl" />
          <p className="mt-12 max-w-md text-3xl font-semibold leading-tight tracking-tight">
            Every crate, from the grower to the kitchen door.
          </p>
          <p className="mt-3 max-w-md text-navy-ink-2">Intelligent order and inventory management for food distribution.</p>
        </div>
      </section>
      <section className="flex items-start justify-center bg-surface px-6 py-12 lg:items-center">
        <Suspense>
          <LoginForm />
        </Suspense>
      </section>
    </main>
  );
}
