/** Suppliers on the left, the depot in the middle, customers on the right. Parcels travel along
 *  the lines; they are hidden for people who prefer reduced motion. */
const LINES = [
  { id: "farm", d: "M40 60 H150 L230 140 H300" },
  { id: "dairy", d: "M40 180 H300" },
  { id: "mill", d: "M40 300 H150 L230 220 H300" },
  { id: "hotel", d: "M300 140 L380 60 H520" },
  { id: "market", d: "M300 160 H420 L440 140 H520" },
  { id: "cafe", d: "M300 200 H420 L440 220 H520" },
  { id: "bistro", d: "M300 220 L380 300 H520" },
];
const STOPS: [number, number, string, "start" | "end"][] = [
  [40, 60, "Growers", "start"],
  [40, 180, "Dairies", "start"],
  [40, 300, "Mills", "start"],
  [520, 60, "Hotels", "end"],
  [520, 140, "Supermarkets", "end"],
  [520, 220, "Cafés", "end"],
  [520, 300, "Restaurants", "end"],
];

export function NetworkMap({ className }: { className?: string }) {
  return (
    <svg viewBox="20 30 520 300" className={className} aria-hidden>
      {LINES.map((line, i) => (
        <g key={line.id}>
          <path id={line.id} d={line.d} fill="none" stroke={i % 2 ? "#338ced" : "#6aabf1"} strokeOpacity={0.55} strokeWidth="5" strokeLinejoin="round" strokeLinecap="round" />
          <rect className="parcel" x="-5" y="-5" width="10" height="10" rx="2" fill="#eaf1fc">
            <animateMotion dur={`${7 + i}s`} begin={`${i * -1.7}s`} repeatCount="indefinite">
              <mpath href={`#${line.id}`} />
            </animateMotion>
          </rect>
        </g>
      ))}
      <rect x="268" y="124" width="64" height="112" rx="10" fill="#0b1b36" stroke="#eaf1fc" strokeWidth="4" />
      {[146, 164, 182, 200, 218].map((y) => (
        <path key={y} d={`M282 ${y} H318`} stroke="#6aabf1" strokeWidth="5" strokeLinecap="round" />
      ))}
      {STOPS.map(([x, y, label, anchor]) => (
        <g key={label}>
          <circle cx={x} cy={y} r="8" fill="#0b1b36" stroke="#eaf1fc" strokeWidth="4" />
          <text x={anchor === "start" ? x - 8 : x + 8} y={y + 26} textAnchor={anchor} fill="#9fb3d3" fontSize="13">
            {label}
          </text>
        </g>
      ))}
    </svg>
  );
}
