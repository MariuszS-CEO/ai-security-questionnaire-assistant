export interface Bar {
  label: string;
  value: number;
  className?: string;
}

export function BarChart({ bars, format = (v) => String(v) }: { bars: Bar[]; format?: (v: number) => string }) {
  const max = Math.max(1, ...bars.map((b) => b.value));
  return (
    <div className="bars">
      {bars.map((b) => (
        <div className="bar-row" key={b.label}>
          <span className="bar-label">{b.label}</span>
          <div className="bar-track">
            <div className={`bar-fill ${b.className ?? ""}`} style={{ width: `${(b.value / max) * 100}%` }} />
          </div>
          <span className="bar-value">{format(b.value)}</span>
        </div>
      ))}
    </div>
  );
}
