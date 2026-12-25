const currency = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const compactCurrency = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  notation: "compact",
  maximumFractionDigits: 1,
});
const integer = new Intl.NumberFormat("en-US");
const dateTime = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const fullDate = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });
const dayOnly = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });

export const money = (value: string | number) => currency.format(Number(value));
export const compactMoney = (value: string | number) =>
  Math.abs(Number(value)) < 10_000 ? currency.format(Number(value)) : compactCurrency.format(Number(value));
export const count = (value: number) => integer.format(value);
export const signed = (value: number) => (value > 0 ? `+${integer.format(value)}` : integer.format(value));
export const when = (iso: string) => dateTime.format(new Date(iso));
export const date = (iso: string) => fullDate.format(new Date(iso));
/** For plain calendar days ("2026-05-01"), which must not shift with the viewer's time zone. */
export const day = (iso: string) => dayOnly.format(new Date(`${iso}T00:00:00Z`));
export const customerRef = (number: number) => `CUS-${String(number).padStart(4, "0")}`;
export const plural = (n: number, one: string, many = `${one}s`) => `${count(n)} ${n === 1 ? one : many}`;

export function ago(iso: string): string {
  const minutes = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60_000));
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 60 * 24) return `${Math.round(minutes / 60)} h ago`;
  return `${plural(Math.round(minutes / 1440), "day")} ago`;
}

/** Exact line total for on-screen estimates: whole cents, never floating-point dollars. */
export const cents = (price: string) => Math.round(Number(price) * 100);

export function daysAgo(n: number): string {
  return new Date(Date.now() - n * 86_400_000).toISOString().slice(0, 10);
}
