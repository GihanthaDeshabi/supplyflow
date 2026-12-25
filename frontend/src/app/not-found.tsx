import Link from "next/link";
import { Mark } from "@/components/brand";
import { Button } from "@/components/ui/button";

export default function NotFound() {
  return (
    <main className="grid min-h-dvh place-items-center text-center">
      <div>
        <Mark className="mx-auto size-10" />
        <h1 className="mt-4 text-xl font-semibold">This page does not exist</h1>
        <p className="mb-5 mt-1 text-sm text-ink-2">The link may be old or mistyped.</p>
        <Button asChild><Link href="/">Go to the overview</Link></Button>
      </div>
    </main>
  );
}
