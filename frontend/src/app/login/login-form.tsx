"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Eye, EyeOff } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/form";
import { api, errorMessage } from "@/lib/api";
import type { User } from "@/lib/types";

const schema = z.object({
  email: z.email("Enter your work email."),
  password: z.string().min(1, "Enter your password."),
});
type Values = z.infer<typeof schema>;

const DEMO = [
  ["admin@supplyflow.example", "Administrator"],
  ["sales@supplyflow.example", "Sales"],
  ["warehouse@supplyflow.example", "Warehouse"],
] as const;

export function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const client = useQueryClient();
  const [visible, setVisible] = useState(false);
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { email: "", password: "" } });
  const { errors } = form.formState;

  const login = useMutation({
    meta: { inlineError: true },
    mutationFn: (body: Values) => api<User>("/auth/login", { method: "POST", body }),
    onSuccess: (user) => {
      client.clear(); // never show the previous person's data
      client.setQueryData(["me"], user);
      const next = params.get("next") ?? "/";
      // Same-site paths only: "//evil.example" would leave the site.
      router.replace(/^\/(?![/\\])/.test(next) ? next : "/");
    },
  });

  return (
    <div className="w-full max-w-sm">
      <h1 className="text-2xl font-semibold tracking-tight">Sign in</h1>
      <p className="mt-1 text-sm text-ink-2">Use your SupplyFlow account.</p>
      <form className="mt-8 space-y-4" noValidate onSubmit={form.handleSubmit((v) => login.mutate(v))}>
        {login.error && (
          <p role="alert" className="rounded-md bg-bad-soft px-3 py-2 text-sm text-bad">
            {errorMessage(login.error)}
          </p>
        )}
        <Field label="Email" error={errors.email?.message}>
          {(p) => <Input {...p} type="email" autoComplete="username" {...form.register("email")} />}
        </Field>
        <Field label="Password" error={errors.password?.message}>
          {(p) => (
            <div className="relative">
              <Input {...p} type={visible ? "text" : "password"} autoComplete="current-password" className="pr-10" {...form.register("password")} />
              <button type="button" className="absolute right-1.5 top-1.5 grid size-6 place-items-center rounded text-ink-2 hover:text-ink" aria-label={visible ? "Hide password" : "Show password"} onClick={() => setVisible(!visible)}>
                {visible ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
              </button>
            </div>
          )}
        </Field>
        <Button type="submit" className="w-full" busy={login.isPending || login.isSuccess}>
          Sign in
        </Button>
      </form>
      <div className="mt-8 border-t pt-5">
        <p className="text-sm font-medium">Demo accounts</p>
        <p className="mt-1 text-xs text-ink-2">Pick a role to fill in the email. The password is DEMO_PASSWORD in your .env file.</p>
        <div className="mt-3 flex flex-wrap gap-2">
          {DEMO.map(([email, label]) => (
            <Button
              key={email}
              size="sm"
              variant="outline"
              onClick={() => {
                form.setValue("email", email);
                form.setFocus("password");
              }}
            >
              {label}
            </Button>
          ))}
        </div>
      </div>
    </div>
  );
}
