"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, Users } from "lucide-react";
import { useTheme } from "next-themes";
import { useState, useSyncExternalStore } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { ActiveBadge } from "@/components/badges";
import { DataTable } from "@/components/data-table";
import { useSignOut } from "@/components/shell";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select } from "@/components/ui/form";
import { Empty, Facts, PageHeader, Panel } from "@/components/ui/surface";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { ROLE_LABEL } from "@/lib/domain";
import { date } from "@/lib/format";
import { showFieldErrors } from "@/lib/form";
import { useList, useMe } from "@/lib/hooks";
import type { Role, User } from "@/lib/types";

const roles = Object.keys(ROLE_LABEL) as [Role, ...Role[]];
const schema = (editing: boolean) =>
  z.object({
    full_name: z.string().trim().min(2, "Enter the full name.").max(120),
    email: z.email("Enter a valid email address."),
    role: z.enum(roles),
    password: z.string().max(128).refine((v) => v.length >= 10 || (editing && v === ""), "Use at least 10 characters."),
  });
type Values = z.infer<ReturnType<typeof schema>>;

function UserForm({ user, onDone }: { user: User | null; onDone: () => void }) {
  const client = useQueryClient();
  const me = useMe().data!;
  const form = useForm<Values>({ resolver: zodResolver(schema(Boolean(user))), defaultValues: { full_name: user?.full_name ?? "", email: user?.email ?? "", role: user?.role ?? "sales", password: "" } });
  const { errors } = form.formState;
  const save = useMutation({
    mutationFn: (body: Partial<Values> & { is_active?: boolean }) => api<User>(user ? `/users/${user.id}` : "/users", { method: user ? "PATCH" : "POST", body }),
    onSuccess: (saved) => {
      client.invalidateQueries({ queryKey: ["/users"] });
      if (saved.id === me.id) client.setQueryData(["me"], saved);
      toast.success(`${saved.full_name} saved`);
      onDone();
    },
    onError: (error) => showFieldErrors(form, error),
  });
  const submit = ({ email, password, ...rest }: Values) => save.mutate(user ? { ...rest, ...(password && { password }) } : { ...rest, email, password });
  return (
    <form noValidate className="space-y-4" onSubmit={form.handleSubmit(submit)}>
      <Field label="Full name" error={errors.full_name?.message}>{(p) => <Input {...p} {...form.register("full_name")} />}</Field>
      <Field label="Email" error={errors.email?.message} hint={user ? "The email cannot be changed." : undefined}>{(p) => <Input {...p} type="email" readOnly={Boolean(user)} {...form.register("email")} />}</Field>
      <Field label="Role" error={errors.role?.message}>{(p) => <Select {...p} {...form.register("role")}>{roles.map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}</Select>}</Field>
      <Field label={user ? "New password (optional)" : "Password"} error={errors.password?.message} hint="At least 10 characters.">{(p) => <Input {...p} type="password" autoComplete="new-password" {...form.register("password")} />}</Field>
      <div className="flex justify-between gap-2 pt-1">
        {user && user.id !== me.id ? <Button variant={user.is_active ? "quietDanger" : "outline"} disabled={save.isPending} onClick={() => save.mutate({ is_active: !user.is_active })}>{user.is_active ? "Deactivate" : "Reactivate"}</Button> : <span />}
        <Button type="submit" busy={save.isPending}>{user ? "Save changes" : "Add user"}</Button>
      </div>
    </form>
  );
}

function UsersPanel() {
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<User | "new" | null>(null);
  const users = useList<User>("/users", { page, page_size: 10 });
  const user = editing === "new" ? null : editing;
  return (
    <Panel title="Users" className="lg:col-span-2" bodyClassName="px-0 pb-0" action={<Button size="sm" onClick={() => setEditing("new")}><Plus />Add user</Button>}>
      <DataTable label="Users" query={users} rowKey={(u) => u.id} onPage={setPage} empty={<Empty icon={Users} title="No users" />}
        columns={[
          { header: "Name", cell: (u) => <><span className="block font-medium">{u.full_name}</span><span className="text-xs text-ink-2">{u.email}</span></> },
          { header: "Role", cell: (u) => ROLE_LABEL[u.role] },
          { header: "Status", cell: (u) => <ActiveBadge active={u.is_active} /> },
          { header: "Added", wide: true, cell: (u) => <span className="text-ink-2">{date(u.created_at)}</span> },
          { header: "Action", align: "right", cell: (u) => <Button size="sm" variant="outline" aria-label={`Edit ${u.full_name}`} onClick={() => setEditing(u)}>Edit</Button> },
        ]} />
      <Dialog open={editing !== null} onOpenChange={(o) => !o && setEditing(null)} title={user ? "Edit user" : "Add user"}>{editing && <UserForm user={user} onDone={() => setEditing(null)} />}</Dialog>
    </Panel>
  );
}

const never = () => () => {};

export default function SettingsPage() {
  const me = useMe().data!;
  const { theme, setTheme } = useTheme();
  const signOut = useSignOut();
  // The stored theme is only known in the browser.
  const mounted = useSyncExternalStore(never, () => true, () => false);
  return (
    <>
      <PageHeader title="Settings" />
      <div className="grid items-start gap-4 lg:grid-cols-3">
        <div className="space-y-4">
          <Panel title="Your account">
            <Facts items={[["Name", me.full_name], ["Email", me.email], ["Role", ROLE_LABEL[me.role]]]} />
            <Button variant="outline" size="sm" className="mt-5" onClick={signOut}>Sign out</Button>
          </Panel>
          <Panel title="Appearance">
            <div role="group" aria-label="Theme" className="grid grid-cols-3 rounded-md border p-0.5">
              {["light", "dark", "system"].map((t) => <button key={t} type="button" aria-pressed={mounted && theme === t} onClick={() => setTheme(t)} className={cn("h-8 rounded text-[13px] capitalize", mounted && theme === t ? "bg-accent-soft font-medium text-accent" : "text-ink-2")}>{t}</button>)}
            </div>
          </Panel>
        </div>
        {me.role === "admin" && <UsersPanel />}
      </div>
    </>
  );
}
