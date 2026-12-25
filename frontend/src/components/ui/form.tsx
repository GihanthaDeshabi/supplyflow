"use client";

import { ChevronDown, Search, X } from "lucide-react";
import { type ComponentProps, type ReactNode, useEffect, useId, useState } from "react";
import { cn } from "@/lib/cn";
import { useDebounced } from "@/lib/hooks";

const control =
  "h-9 w-full rounded-md border border-line-strong bg-surface px-3 text-sm text-ink placeholder:text-ink-2/80 aria-invalid:border-mark-bad disabled:opacity-60";

export function Input({ className, ...props }: ComponentProps<"input">) {
  return <input className={cn(control, className)} {...props} />;
}

export function Textarea({ className, ...props }: ComponentProps<"textarea">) {
  return <textarea className={cn(control, "h-auto min-h-20 py-2", className)} {...props} />;
}

export function Select({ className, children, ...props }: ComponentProps<"select">) {
  return (
    <span className={cn("relative block", className)}>
      <select className={cn(control, "appearance-none pr-8")} {...props}>
        {children}
      </select>
      <ChevronDown className="pointer-events-none absolute right-2.5 top-2.5 size-4 text-ink-2" aria-hidden />
    </span>
  );
}

/** Label, control and error message, wired together for screen readers. */
export function Field({
  label,
  error,
  hint,
  className,
  children,
}: {
  label: string;
  error?: string;
  hint?: string;
  className?: string;
  children: (props: { id: string; "aria-invalid": boolean; "aria-describedby"?: string }) => ReactNode;
}) {
  const id = useId();
  const note = error ?? hint;
  return (
    <div className={cn("space-y-1.5", className)}>
      <label htmlFor={id} className="block text-[13px] font-medium">
        {label}
      </label>
      {children({ id, "aria-invalid": Boolean(error), "aria-describedby": note ? `${id}-note` : undefined })}
      {note && (
        <p id={`${id}-note`} className={cn("text-xs", error ? "text-bad" : "text-ink-2")} role={error && "alert"}>
          {note}
        </p>
      )}
    </div>
  );
}

/** Reports a value only once typing pauses, so each keystroke does not become a request. */
export function SearchBox({
  value,
  onChange,
  label,
  className,
}: {
  value: string;
  onChange: (value: string) => void;
  label: string;
  className?: string;
}) {
  const [text, setText] = useState(value);
  const [seen, setSeen] = useState(value);
  const settled = useDebounced(text);
  if (value !== seen) {
    // The URL changed from outside, for example through the back button or "Clear filters".
    setSeen(value);
    if (value !== settled) setText(value);
  }
  useEffect(() => {
    if (settled !== value && settled === text) onChange(settled);
    // Only a settled edit may trigger a search, not an outside change of `value`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settled]);
  return (
    <div className={cn("relative", className)}>
      <Search className="pointer-events-none absolute left-3 top-2.5 size-4 text-ink-2" aria-hidden />
      <Input
        type="text"
        role="searchbox"
        aria-label={label}
        placeholder={label}
        className="px-9"
        value={text}
        maxLength={100}
        onChange={(e) => setText(e.target.value)}
      />
      {text && (
        <button
          type="button"
          aria-label="Clear search"
          className="absolute right-1.5 top-1.5 grid size-6 place-items-center rounded text-ink-2 hover:text-ink"
          onClick={() => setText("")}
        >
          <X className="size-3.5" />
        </button>
      )}
    </div>
  );
}
