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
    const parsed = JSON.parse(dataJson) as unknown;
    if (parsed !== null && typeof parsed === "object" && !Array.isArray(parsed)) {
      return parsed as Record<string, unknown>;
    }
    return { value: parsed };
  } catch {
    return {};
  }
}

export function shortStatus(status: string): string {
  return status.replaceAll("_", " ").replace(/\b\w/g, (char) => char.toUpperCase());
}

// Same wording as the timeline (backend/app/engine/story.py).
const COMPETITION_LABELS: Record<string, string> = {
  pure_strength: "Strength",
  endurance_mental: "Endurance and mental",
  physical_mental: "Physical and mental",
  full_blend: "Mixed skills",
  crapshoot: "Luck",
};

export function competitionLabel(category: string): string {
  return COMPETITION_LABELS[category] ?? shortStatus(category);
}

/** "COMP_BEAST" -> "Comp Beast". */
export function archetypeLabel(archetype: string): string {
  return shortStatus(archetype.toLowerCase());
}
