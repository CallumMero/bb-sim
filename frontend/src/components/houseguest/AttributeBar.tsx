interface AttributeBarProps {
  label: string;
  value: number;
}

export function AttributeBar({ label, value }: AttributeBarProps) {
  const normalizedValue = Number.isFinite(value) ? value : 0;
  const width = Math.max(0, Math.min(100, normalizedValue));
  const tone = width >= 70 ? "bg-[var(--accent-cyan)]" : width >= 45 ? "bg-[var(--accent-gold)]" : "bg-[var(--accent-rose)]";
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-xs">
        <span className="text-[var(--text-muted)]">{label}</span>
        <span className="text-[var(--text-main)]">{normalizedValue.toFixed(0)}</span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-[var(--bg-soft)]">
        <div className={`h-full ${tone}`} style={{ width: `${width}%` }} />
      </div>
    </div>
  );
}
