import { useMemo, useState } from "react";

import { adjustProbability, forceNomination, triggerEvent } from "../../services/api";
import { useProducerStore } from "../../stores/producerStore";
import type { Houseguest } from "../../types/simulation";
import { AttributeEditor } from "./AttributeEditor";
import { TwistInjector } from "./TwistInjector";

interface ProducerPanelProps {
  seasonId: number;
  houseguests: Houseguest[];
}

export function ProducerPanel({ seasonId, houseguests }: ProducerPanelProps) {
  const producerModeEnabled = useProducerStore((state) => state.producerModeEnabled);
  const setProducerModeEnabled = useProducerStore((state) => state.setProducerModeEnabled);
  const producerApiKey = useProducerStore((state) => state.producerApiKey);
  const setProducerApiKey = useProducerStore((state) => state.setProducerApiKey);
  const [status, setStatus] = useState("");
  const [forceNomineeA, setForceNomineeA] = useState<number>(houseguests[0]?.id ?? 0);
  const [forceNomineeB, setForceNomineeB] = useState<number>(houseguests[1]?.id ?? 0);
  const [forceHoH, setForceHoH] = useState<number>(houseguests[2]?.id ?? 0);
  const [eventType, setEventType] = useState("argument");
  const [eventTargets, setEventTargets] = useState<string>("");
  const [adjustHouseguestId, setAdjustHouseguestId] = useState<number>(houseguests[0]?.id ?? 0);
  const [adjustCategory, setAdjustCategory] = useState("physical");
  const [adjustMagnitude, setAdjustMagnitude] = useState(5);
  const [busy, setBusy] = useState(false);

  const activeHouseguests = useMemo(
    () => houseguests.filter((houseguest) => houseguest.status === "active"),
    [houseguests],
  );
  const availableIds = new Set(activeHouseguests.map((houseguest) => houseguest.id));
  const fallbackA = activeHouseguests[0]?.id ?? 0;
  const fallbackB = activeHouseguests[1]?.id ?? fallbackA;
  const resolvedForceHoH = availableIds.has(forceHoH) ? forceHoH : fallbackA;
  const resolvedForceNomineeA = availableIds.has(forceNomineeA) ? forceNomineeA : fallbackA;
  const resolvedForceNomineeB = availableIds.has(forceNomineeB) ? forceNomineeB : fallbackB;
  const resolvedAdjustHouseguestId = availableIds.has(adjustHouseguestId) ? adjustHouseguestId : fallbackA;
  const hasSelectableHouseguests = houseguests.length > 0 && fallbackA > 0;
  const parseBoundedNumber = (rawValue: string, min: number, max: number): number => {
    const parsed = Number(rawValue);
    if (!Number.isFinite(parsed)) {
      return min;
    }
    return Math.max(min, Math.min(max, parsed));
  };

  if (!producerModeEnabled) {
    return (
      <div className="space-y-2">
        <p className="panel-subtle">Producer mode is currently off.</p>
        <button
          type="button"
          onClick={() => setProducerModeEnabled(true)}
          className="rounded border border-[var(--accent-gold)] px-3 py-1 text-sm text-[var(--accent-gold)]"
        >
          Enable Producer Mode
        </button>
      </div>
    );
  }

  const applyForceNomination = async (): Promise<void> => {
    if (!hasSelectableHouseguests) {
      setStatus("No houseguests loaded yet.");
      return;
    }
    if (resolvedForceNomineeA === resolvedForceNomineeB) {
      setStatus("Nominee A and Nominee B must be different.");
      return;
    }
    if (resolvedForceHoH === resolvedForceNomineeA || resolvedForceHoH === resolvedForceNomineeB) {
      setStatus("HoH cannot also be a nominee.");
      return;
    }
    setBusy(true);
    try {
      await forceNomination(seasonId, {
        hoh_id: resolvedForceHoH,
        nominee_1_id: resolvedForceNomineeA,
        nominee_2_id: resolvedForceNomineeB,
      });
      setStatus("Forced nomination registered.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Failed to register forced nomination.");
    } finally {
      setBusy(false);
    }
  };

  const applyEventTrigger = async (): Promise<void> => {
    const targets = Array.from(
      new Set(
        eventTargets
          .split(",")
          .map((entry) => Number(entry.trim()))
          .filter((value) => Number.isFinite(value) && value > 0),
      ),
    );
    if (eventTargets.trim().length > 0 && targets.length === 0) {
      setStatus("Enter at least one valid numeric houseguest id (for example: 1,2).");
      return;
    }
    setBusy(true);
    try {
      await triggerEvent(seasonId, {
        event_type: eventType,
        involved_houseguest_ids: targets.length > 0 ? targets : undefined,
        description: `Producer-triggered ${eventType} event.`,
      });
      setStatus("Event triggered.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Failed to trigger event.");
    } finally {
      setBusy(false);
    }
  };

  const applyAdjustProbability = async (): Promise<void> => {
    if (!hasSelectableHouseguests) {
      setStatus("No houseguests loaded yet.");
      return;
    }
    setBusy(true);
    try {
      await adjustProbability(seasonId, {
        houseguest_id: resolvedAdjustHouseguestId,
        competition_category: adjustCategory,
        magnitude: adjustMagnitude,
        duration_days: 2,
      });
      setStatus("Probability adjustment applied.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Failed to apply probability adjustment.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="panel-title">Producer Mode</h3>
        <button
          type="button"
          onClick={() => setProducerModeEnabled(false)}
          className="rounded border border-[var(--line)] px-2 py-1 text-xs text-[var(--text-muted)]"
        >
          Disable
        </button>
      </div>

      <label className="block space-y-1 rounded-lg border border-[var(--line)] p-3 text-sm">
        <span className="text-[var(--text-muted)]">Producer API Key</span>
        <input
          value={producerApiKey}
          onChange={(event) => setProducerApiKey(event.target.value)}
          disabled={busy}
          className="w-full rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1"
        />
      </label>

      <TwistInjector seasonId={seasonId} />
      <AttributeEditor seasonId={seasonId} houseguests={houseguests} />

      <section className="space-y-2 rounded-lg border border-[var(--line)] p-3">
        <h4 className="text-sm font-semibold">Force Nomination</h4>
        <div className="grid gap-2 md:grid-cols-4">
          <select
            value={resolvedForceHoH}
            onChange={(event) => setForceHoH(Number(event.target.value))}
            disabled={busy || !hasSelectableHouseguests}
            className="rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1 text-sm"
          >
            {activeHouseguests.map((houseguest) => (
              <option key={houseguest.id} value={houseguest.id}>
                HoH: {houseguest.name}
              </option>
            ))}
          </select>
          <select
            value={resolvedForceNomineeA}
            onChange={(event) => setForceNomineeA(Number(event.target.value))}
            disabled={busy || !hasSelectableHouseguests}
            className="rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1 text-sm"
          >
            {activeHouseguests.map((houseguest) => (
              <option key={houseguest.id} value={houseguest.id}>
                Nom A: {houseguest.name}
              </option>
            ))}
          </select>
          <select
            value={resolvedForceNomineeB}
            onChange={(event) => setForceNomineeB(Number(event.target.value))}
            disabled={busy || !hasSelectableHouseguests}
            className="rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1 text-sm"
          >
            {activeHouseguests.map((houseguest) => (
              <option key={houseguest.id} value={houseguest.id}>
                Nom B: {houseguest.name}
              </option>
            ))}
          </select>
          <button
            type="button"
            disabled={busy || !hasSelectableHouseguests}
            className="rounded border border-[var(--accent-gold)] px-2 py-1 text-sm text-[var(--accent-gold)]"
            onClick={() => void applyForceNomination()}
          >
            Override
          </button>
        </div>
      </section>

      <section className="space-y-2 rounded-lg border border-[var(--line)] p-3">
        <h4 className="text-sm font-semibold">Event Trigger</h4>
        <div className="grid gap-2 md:grid-cols-4">
          <select
            value={eventType}
            onChange={(event) => setEventType(event.target.value)}
            disabled={busy}
            className="rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1 text-sm"
          >
            <option value="argument">argument</option>
            <option value="bonding">bonding</option>
            <option value="alliance_reveal">alliance_reveal</option>
            <option value="have_not_selection">have_not_selection</option>
          </select>
          <input
            type="text"
            placeholder="IDs: 1,2"
            value={eventTargets}
            onChange={(event) => setEventTargets(event.target.value)}
            disabled={busy}
            className="rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1 text-sm"
          />
          <button
            type="button"
            disabled={busy}
            className="rounded border border-[var(--accent-gold)] px-2 py-1 text-sm text-[var(--accent-gold)]"
            onClick={() => void applyEventTrigger()}
          >
            Trigger
          </button>
        </div>
      </section>

      <section className="space-y-2 rounded-lg border border-[var(--line)] p-3">
        <h4 className="text-sm font-semibold">Probability Adjuster</h4>
        <div className="grid gap-2 md:grid-cols-4">
          <select
            value={resolvedAdjustHouseguestId}
            onChange={(event) => setAdjustHouseguestId(Number(event.target.value))}
            disabled={busy || !hasSelectableHouseguests}
            className="rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1 text-sm"
          >
            {activeHouseguests.map((houseguest) => (
              <option key={houseguest.id} value={houseguest.id}>
                {houseguest.name}
              </option>
            ))}
          </select>
          <select
            value={adjustCategory}
            onChange={(event) => setAdjustCategory(event.target.value)}
            disabled={busy}
            className="rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1 text-sm"
          >
            <option value="endurance">endurance</option>
            <option value="physical">physical</option>
            <option value="mental">mental</option>
            <option value="skill">skill</option>
            <option value="social">social</option>
            <option value="crapshoot">crapshoot</option>
          </select>
          <input
            type="number"
            min={-20}
            max={20}
            value={adjustMagnitude}
            onChange={(event) => setAdjustMagnitude(parseBoundedNumber(event.target.value, -20, 20))}
            disabled={busy}
            className="rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1 text-sm"
          />
          <button
            type="button"
            disabled={busy || !hasSelectableHouseguests}
            className="rounded border border-[var(--accent-gold)] px-2 py-1 text-sm text-[var(--accent-gold)]"
            onClick={() => void applyAdjustProbability()}
          >
            Apply
          </button>
        </div>
      </section>
      {!hasSelectableHouseguests && <p className="panel-subtle">No houseguests are available for producer actions yet.</p>}
      {status && <p className="panel-subtle">{status}</p>}
    </div>
  );
}
