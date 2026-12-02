/** Parse API timestamps. Naive values from SQLite are treated as UTC. */
export function parseApiDate(value: string | number | Date): Date {
  if (value instanceof Date) return value;
  if (typeof value === "number") return new Date(value);
  const raw = value.trim();
  if (!raw) return new Date(NaN);
  // Already has timezone (Z or ±HH:MM)
  if (/[zZ]$|[+-]\d{2}:?\d{2}$/.test(raw)) {
    return new Date(raw);
  }
  // "YYYY-MM-DD HH:MM:SS(.sss)?" or ISO without zone → UTC
  if (/^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}/.test(raw)) {
    const iso = raw.includes("T") ? raw : raw.replace(" ", "T");
    return new Date(`${iso}Z`);
  }
  return new Date(raw);
}

export function formatLocalDateTime(
  value: string | number | Date,
  opts?: Intl.DateTimeFormatOptions,
): string {
  const d = parseApiDate(value);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
    ...opts,
  });
}

/** Axis label for observability timeline buckets (always local clock). */
export function formatTimelineSlotLabel(tsMs: number, windowMinutes: number): string {
  const d = new Date(tsMs);
  if (windowMinutes >= 1440) {
    return d.toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    });
  }
  return d.toLocaleTimeString(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}
