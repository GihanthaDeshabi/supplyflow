"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { api } from "@/lib/api";
import { showFieldErrors } from "@/lib/form";
import { useCategories } from "@/lib/hooks";
import type { Product } from "@/lib/types";
import { Button } from "./ui/button";
import { Dialog } from "./ui/dialog";
import { Field, Input, Select, Textarea } from "./ui/form";

const whole = z.string().regex(/^\d{1,6}$/, "Enter a whole number.");
const schema = z.object({
  sku: z.string().trim().regex(/^[A-Za-z0-9][A-Za-z0-9-]{2,31}$/, "Use 3 to 32 letters, digits or dashes."),
  name: z.string().trim().min(2, "Enter the product name.").max(160),
  description: z.string().max(2000),
  category_id: z.string().min(1, "Choose a category."),
  // Kept as text all the way to the server, so the price never becomes a floating-point number.
  unit_price: z.string().trim().regex(/^\d{1,10}(\.\d{1,2})?$/, "Enter a price such as 12.50.").refine((v) => Number(v) > 0, "The price must be above zero."),
  unit: z.string().trim().min(1, "For example: 5 kg crate.").max(30),
  opening_stock: whole,
  reorder_level: whole,
});
type Values = z.infer<typeof schema>;

function ProductForm({ product, onDone }: { product?: Product; onDone: (p: Product) => void }) {
  const client = useQueryClient();
  const categories = useCategories();
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: product
      ? { ...product, category_id: product.category.id, opening_stock: "0", reorder_level: "0" }
      : { sku: "", name: "", description: "", category_id: "", unit_price: "", unit: "", opening_stock: "0", reorder_level: "0" },
  });
  const { errors } = form.formState;
  const save = useMutation({
    mutationFn: ({ sku, opening_stock, reorder_level, ...common }: Values) =>
      product
        ? api<Product>(`/products/${product.id}`, { method: "PATCH", body: { ...common } })
        : api<Product>("/products", { method: "POST", body: { ...common, sku, opening_stock: Number(opening_stock), reorder_level: Number(reorder_level) } }),
    onSuccess: (saved) => {
      client.setQueryData(["/products", saved.id], saved);
      for (const key of ["/products", "/inventory", "/inventory/low-stock"]) client.invalidateQueries({ queryKey: [key] });
      toast.success(product ? "Product saved" : `${saved.name} added`);
      onDone(saved);
    },
    onError: (error) => showFieldErrors(form, error),
  });
  return (
    <form noValidate className="grid grid-cols-2 gap-4" onSubmit={form.handleSubmit((v) => save.mutate(v))}>
      <Field label="Product name" className="col-span-2" error={errors.name?.message}>{(p) => <Input {...p} {...form.register("name")} />}</Field>
      <Field label="SKU" error={errors.sku?.message} hint={product && "The SKU cannot be changed."}>{(p) => <Input {...p} className="font-mono uppercase" readOnly={Boolean(product)} {...form.register("sku")} />}</Field>
      <Field label="Category" error={errors.category_id?.message}>
        {(p) => <Select {...p} key={categories.data ? "ready" : "loading"} {...form.register("category_id")}><option value="">Choose…</option>{categories.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select>}
      </Field>
      <Field label="Unit price (USD)" error={errors.unit_price?.message}>{(p) => <Input {...p} inputMode="decimal" {...form.register("unit_price")} />}</Field>
      <Field label="Sold per" error={errors.unit?.message}>{(p) => <Input {...p} placeholder="5 kg crate" {...form.register("unit")} />}</Field>
      {!product && (
        <>
          <Field label="Opening stock" error={errors.opening_stock?.message}>{(p) => <Input {...p} inputMode="numeric" {...form.register("opening_stock")} />}</Field>
          <Field label="Reorder level" error={errors.reorder_level?.message}>{(p) => <Input {...p} inputMode="numeric" {...form.register("reorder_level")} />}</Field>
        </>
      )}
      <Field label="Description (optional)" className="col-span-2" error={errors.description?.message}>{(p) => <Textarea {...p} {...form.register("description")} />}</Field>
      <Button type="submit" className="col-span-2" busy={save.isPending}>{product ? "Save changes" : "Add product"}</Button>
    </form>
  );
}

export function ProductDialog({ open, onOpenChange, product, onSaved }: { open: boolean; onOpenChange: (o: boolean) => void; product?: Product; onSaved?: (p: Product) => void }) {
  return (
    <Dialog side open={open} onOpenChange={onOpenChange} title={product ? "Edit product" : "Add product"}>
      <ProductForm product={product} onDone={(p) => { onOpenChange(false); onSaved?.(p); }} />
    </Dialog>
  );
}
