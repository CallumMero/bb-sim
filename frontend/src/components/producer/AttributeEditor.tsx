import { useEffect, useMemo, useState } from "react";

import { modifyAttribute } from "../../services/api";
import type { Houseguest } from "../../types/simulation";

interface AttributeEditorProps {
  seasonId: number;
  houseguests: Houseguest[];
}

export function AttributeEditor({ seasonId, houseguests }: AttributeEditorProps) {
  const [selectedHouseguestId, setSelectedHouseguestId] = useState<number | null>(null);
  const [selectedStat, setSelectedStat] = useState("strength");
  const [selectedValue, setSelectedValue] = useState(50);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  const selectedHouseguest = useMemo(
    () => houseguests.find((houseguest) => houseguest.id === selectedHouseguestId) ?? null,
    [houseguests, selectedHouseguestId],
  );
  const statNames = selectedHouseguest !== null ? Object.keys(selectedHouseguest.attributes) : [];
  const resolvedStat = statNames.includes(selectedStat) ? selectedStat : (statNames[0] ?? "");
  const hasSelection = selectedHouseguestId !== null && resolvedStat !== "";

  useEffect(() => {
    if (selectedHouseguest === null || resolvedStat === "") {
      return;
    }
    const stat = selectedHouseguest.attributes[resolvedStat];
    const nextValue = Number(stat?.effective_value ?? stat?.current_value ?? 50);
    if (!Number.isFinite(nextValue)) {
      setSelectedValue(50);
      return;
    }
    setSelectedValue(Math.max(1, Math.min(100, Math.round(nextValue))));
  }, [resolvedStat, selectedHouseguest]);

  const submit = async (): Promise<void> => {
    if (!hasSelection) {
      setStatus("Select a houseguest and attribute first.");
      return;
    }
    setBusy(true);
    try {
      await modifyAttribute(seasonId, {
        houseguest_id: selectedHouseguestId,
        stat_name: resolvedStat,
        new_value: selectedValue,
        update_base: false,
      });
      setStatus("Attribute updated.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Failed to update attribute.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-2 rounded-lg border border-[var(--line)] p-3">
      <h4 className="text-sm font-semibold">Attribute Editor</h4>
      <div className="grid gap-2 md:grid-cols-4">
        <select
          value={selectedHouseguestId ?? ""}
          onChange={(event) => setSelectedHouseguestId(event.target.value === "" ? null : Number(event.target.value))}
          disabled={busy}
          className="rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1 text-sm"
        >
          <option value="">Select HG</option>
          {houseguests.map((houseguest) => (
            <option key={houseguest.id} value={houseguest.id}>
              {houseguest.name}
            </option>
          ))}
        </select>
        <select
          value={resolvedStat}
          onChange={(event) => setSelectedStat(event.target.value)}
          disabled={busy || statNames.length === 0}
          className="rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1 text-sm"
        >
          {statNames.map((stat) => (
            <option key={stat} value={stat}>
              {stat}
            </option>
          ))}
        </select>
        <input
          type="range"
          min={1}
          max={100}
          value={selectedValue}
          onChange={(event) => setSelectedValue(Number(event.target.value))}
          disabled={busy || !hasSelection}
        />
        <button
          type="button"
          onClick={() => void submit()}
          disabled={busy || !hasSelection}
          className="rounded border border-[var(--accent-gold)] px-3 py-1 text-sm text-[var(--accent-gold)]"
        >
          Apply
        </button>
      </div>
      <p className="panel-subtle">
        Hidden stat edits directly influence competition and social probabilities.
      </p>
      {status && <p className="panel-subtle">{status}</p>}
    </div>
  );
}
