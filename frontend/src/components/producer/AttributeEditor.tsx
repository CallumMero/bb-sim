import { useMemo, useState } from "react";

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

  const selectedHouseguest = useMemo(
    () => houseguests.find((houseguest) => houseguest.id === selectedHouseguestId) ?? null,
    [houseguests, selectedHouseguestId],
  );
  const statNames = selectedHouseguest !== null ? Object.keys(selectedHouseguest.attributes) : [];

  const submit = async (): Promise<void> => {
    if (selectedHouseguestId === null) {
      return;
    }
    await modifyAttribute(seasonId, {
      houseguest_id: selectedHouseguestId,
      stat_name: selectedStat,
      new_value: selectedValue,
      update_base: false,
    });
    setStatus("Attribute updated.");
  };

  return (
    <div className="space-y-2 rounded-lg border border-[var(--line)] p-3">
      <h4 className="text-sm font-semibold">Attribute Editor</h4>
      <div className="grid gap-2 md:grid-cols-4">
        <select
          value={selectedHouseguestId ?? ""}
          onChange={(event) => setSelectedHouseguestId(Number(event.target.value))}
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
          value={selectedStat}
          onChange={(event) => setSelectedStat(event.target.value)}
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
        />
        <button
          type="button"
          onClick={() => void submit()}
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
