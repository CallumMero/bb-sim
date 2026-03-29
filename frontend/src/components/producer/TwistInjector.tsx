import { useState } from "react";

import { injectTwist } from "../../services/api";

interface TwistInjectorProps {
  seasonId: number;
}

const TWISTS = ["double_eviction", "battle_back", "secret_power", "hacker", "pandoras_box"];

export function TwistInjector({ seasonId }: TwistInjectorProps) {
  const [twistType, setTwistType] = useState("double_eviction");
  const [targetWeek, setTargetWeek] = useState(1);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  const parseWeek = (rawValue: string): number => {
    const parsed = Number(rawValue);
    if (!Number.isFinite(parsed)) {
      return 1;
    }
    return Math.max(1, Math.trunc(parsed));
  };

  const submit = async (): Promise<void> => {
    setBusy(true);
    try {
      const response = await injectTwist(seasonId, { twist_type: twistType, target_week: targetWeek });
      setStatus(`Injected ${String(response.scheduled_twist ? "successfully" : "with warning")}`);
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Failed to inject twist.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-2 rounded-lg border border-[var(--line)] p-3">
      <h4 className="text-sm font-semibold">Twist Injector</h4>
      <div className="grid gap-2 md:grid-cols-3">
        <select
          value={twistType}
          onChange={(event) => setTwistType(event.target.value)}
          disabled={busy}
          className="rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1 text-sm"
        >
          {TWISTS.map((twist) => (
            <option key={twist} value={twist}>
              {twist}
            </option>
          ))}
        </select>
        <input
            type="number"
            value={targetWeek}
            min={1}
            onChange={(event) => setTargetWeek(parseWeek(event.target.value))}
            disabled={busy}
            className="rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1 text-sm"
          />
        <button
          type="button"
          disabled={busy}
          onClick={() => void submit()}
          className="rounded border border-[var(--accent-gold)] px-3 py-1 text-sm text-[var(--accent-gold)]"
        >
          Inject
        </button>
      </div>
      {status && <p className="panel-subtle">{status}</p>}
    </div>
  );
}
