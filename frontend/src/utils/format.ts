export function asPercent(value: number, digits = 1): string {
  return `${(value * 100).toFixed(digits)}%`;
}

export function asSigned(value: number, digits = 1): string {
  const prefix = value > 0 ? "+" : "";
  return `${prefix}${value.toFixed(digits)}`;
}

export function parseEventData(dataJson?: string): Record<string, unknown> {
  if (!dataJson) {
    return {};
  }
  try {
    return JSON.parse(dataJson) as Record<string, unknown>;
  } catch {
    return {};
  }
}

export function shortStatus(status: string): string {
  return status.replaceAll("_", " ").replace(/\b\w/g, (char) => char.toUpperCase());
}
