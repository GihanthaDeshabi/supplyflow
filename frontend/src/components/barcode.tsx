import { cn } from "@/lib/cn";

/** Code 39, a real and scannable symbology. Each character is nine bars and spaces (starting
 *  with a bar); "w" marks the wide ones. */
const CODE39: Record<string, string> = {
  "0": "nnnwwnwnn", "1": "wnnwnnnnw", "2": "nnwwnnnnw", "3": "wnwwnnnnn", "4": "nnnwwnnnw",
  "5": "wnnwwnnnn", "6": "nnwwwnnnn", "7": "nnnwnnwnw", "8": "wnnwnnwnn", "9": "nnwwnnwnn",
  A: "wnnnnwnnw", B: "nnwnnwnnw", C: "wnwnnwnnn", D: "nnnnwwnnw", E: "wnnnwwnnn", F: "nnwnwwnnn",
  G: "nnnnnwwnw", H: "wnnnnwwnn", I: "nnwnnwwnn", J: "nnnnwwwnn", K: "wnnnnnnww", L: "nnwnnnnww",
  M: "wnwnnnnwn", N: "nnnnwnnww", O: "wnnnwnnwn", P: "nnwnwnnwn", Q: "nnnnnnwww", R: "wnnnnnwwn",
  S: "nnwnnnwwn", T: "nnnnwnwwn", U: "wwnnnnnnw", V: "nwwnnnnnw", W: "wwwnnnnnn", X: "nwnnwnnnw",
  Y: "wwnnwnnnn", Z: "nwwnwnnnn", "-": "nwnnnnwnw", "*": "nwnnwnwnn",
};

export function Barcode({ value, className }: { value: string; className?: string }) {
  let x = 10; // quiet zone, so scanners can find the start
  const bars: { x: number; width: number }[] = [];
  for (const character of `*${value.toUpperCase()}*`) {
    const pattern = CODE39[character];
    if (!pattern) return null;
    [...pattern].forEach((element, i) => {
      const width = element === "w" ? 3 : 1;
      if (i % 2 === 0) bars.push({ x, width });
      x += width;
    });
    x += 1;
  }
  return (
    <svg role="img" aria-label={`Barcode ${value}`} viewBox={`0 0 ${x + 9} 30`} preserveAspectRatio="none" shapeRendering="crispEdges" className={cn("h-10 w-full bg-white", className)}>
      {bars.map((bar) => (
        <rect key={bar.x} x={bar.x} width={bar.width} y="2" height="26" fill="#0b1b36" />
      ))}
    </svg>
  );
}
