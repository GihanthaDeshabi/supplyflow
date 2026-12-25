"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { api } from "@/lib/api";
import { CUSTOMER_TYPES } from "@/lib/domain";
import { showFieldErrors } from "@/lib/form";
import type { Customer, CustomerType } from "@/lib/types";
import { Button } from "./ui/button";
import { Dialog } from "./ui/dialog";
import { Field, Input, Select } from "./ui/form";

const address = z.object({
  line1: z.string().trim().min(3, "Enter the street and number.").max(200),
  city: z.string().trim().min(2, "Enter the city.").max(100),
  postal_code: z.string().trim().min(2, "Enter the postal code.").max(20),
});
const schema = z.object({
  company_name: z.string().trim().min(2, "Enter the company name.").max(160),
  contact_person: z.string().trim().min(2, "Enter the contact person.").max(120),
  email: z.email("Enter a valid email address."),
  phone: z.string().trim().regex(/^\+?[0-9][0-9 ()-]{6,24}$/, "Use digits, for example +1 555 0100."),
  customer_type: z.enum(Object.keys(CUSTOMER_TYPES) as [CustomerType, ...CustomerType[]]),
  billing_address: address,
  delivery_address: address,
});
type Values = z.infer<typeof schema>;

const blank = { line1: "", city: "", postal_code: "" };

function CustomerForm({ customer, onDone }: { customer?: Customer; onDone: (c: Customer) => void }) {
  const client = useQueryClient();
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: customer
      ? { ...customer, billing_address: customer.billing_address ?? blank, delivery_address: customer.delivery_address ?? blank }
      : { company_name: "", contact_person: "", email: "", phone: "", customer_type: "restaurant", billing_address: blank, delivery_address: blank },
  });
  const { errors } = form.formState;
  const [same, setSame] = useState(!customer);

  const save = useMutation({
    mutationFn: (body: Values) => api<Customer>(customer ? `/customers/${customer.id}` : "/customers", { method: customer ? "PATCH" : "POST", body }),
    onSuccess: (saved) => {
      client.setQueryData(["/customers", saved.id], saved);
      client.invalidateQueries({ queryKey: ["/customers"] });
      toast.success(customer ? "Customer saved" : `${saved.company_name} added`);
      onDone(saved);
    },
    onError: (error) => showFieldErrors(form, error),
  });

  const submit = (event: React.FormEvent) => {
    if (same) form.setValue("delivery_address", form.getValues("billing_address"));
    return form.handleSubmit((v) => save.mutate(v))(event);
  };

  const addressFields = (name: "billing_address" | "delivery_address") => (
    <div className="grid grid-cols-2 gap-4">
      <Field label="Street" className="col-span-2" error={errors[name]?.line1?.message}>{(p) => <Input {...p} {...form.register(`${name}.line1`)} />}</Field>
      <Field label="City" error={errors[name]?.city?.message}>{(p) => <Input {...p} {...form.register(`${name}.city`)} />}</Field>
      <Field label="Postal code" error={errors[name]?.postal_code?.message}>{(p) => <Input {...p} {...form.register(`${name}.postal_code`)} />}</Field>
    </div>
  );

  return (
    <form noValidate onSubmit={submit} className="space-y-6">
      <div className="grid grid-cols-2 gap-4">
        <Field label="Company name" className="col-span-2" error={errors.company_name?.message}>{(p) => <Input {...p} {...form.register("company_name")} />}</Field>
        <Field label="Contact person" error={errors.contact_person?.message}>{(p) => <Input {...p} {...form.register("contact_person")} />}</Field>
        <Field label="Customer type" error={errors.customer_type?.message}>
          {(p) => <Select {...p} {...form.register("customer_type")}>{Object.entries(CUSTOMER_TYPES).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select>}
        </Field>
        <Field label="Email" error={errors.email?.message}>{(p) => <Input {...p} type="email" {...form.register("email")} />}</Field>
        <Field label="Phone" error={errors.phone?.message}>{(p) => <Input {...p} type="tel" {...form.register("phone")} />}</Field>
      </div>
      <fieldset><legend className="mb-3 text-sm font-semibold">Billing address</legend>{addressFields("billing_address")}</fieldset>
      <fieldset>
        <legend className="mb-3 text-sm font-semibold">Delivery address</legend>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="size-4 accent-[var(--accent)]" checked={same} onChange={(e) => setSame(e.target.checked)} />Same as billing address</label>
        {!same && <div className="mt-4">{addressFields("delivery_address")}</div>}
      </fieldset>
      <Button type="submit" className="w-full" busy={save.isPending}>{customer ? "Save changes" : "Add customer"}</Button>
    </form>
  );
}

export function CustomerDialog({ open, onOpenChange, customer, onSaved }: { open: boolean; onOpenChange: (o: boolean) => void; customer?: Customer; onSaved?: (c: Customer) => void }) {
  return (
    <Dialog side open={open} onOpenChange={onOpenChange} title={customer ? "Edit customer" : "Add customer"}>
      <CustomerForm customer={customer} onDone={(c) => { onOpenChange(false); onSaved?.(c); }} />
    </Dialog>
  );
}
