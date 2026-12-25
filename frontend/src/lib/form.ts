import type { FieldValues, Path, UseFormReturn } from "react-hook-form";
import { ApiError } from "./api";

/** Puts server-side validation messages next to the fields they belong to. */
export function showFieldErrors<T extends FieldValues>(form: UseFormReturn<T>, error: unknown) {
  if (!(error instanceof ApiError)) return;
  for (const { field, message } of error.fields) form.setError(field as Path<T>, { message });
}
