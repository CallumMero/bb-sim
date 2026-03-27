import { useState } from "react";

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
    await forceNomination(seasonId, {
      hoh_id: forceHoH,
      nominee_1_id: forceNomineeA,
      nominee_2_id: forceNomineeB,
    });
    setStatus("Forced nomination registered.");
  };

  const applyEventTrigger = async (): Promise<void> => {
    const targets = eventTargets
      .split(",")
      .map((entry) => Number(entry.trim()))
      .filter((value) => Number.isFinite(value) && value > 0);
    await triggerEvent(seasonId, {
      event_type: eventType,
      involved_houseguest_ids: targets,
      description: `Producer-triggered ${eventType} event.`,
    });
    setStatus("Event triggered.");
  };

  const applyAdjustProbability = async (): Promise<void> => {
    await adjustProbability(seasonId, {
      houseguest_id: adjustHouseguestId,
      competition_category: adjustCategory,
      magnitude: adjustMagnitude,
      duration_days: 2,
    });
    setStatus("Probability adjustment applied.");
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
          className="w-full rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1"
        />
      </label>

      <TwistInjector seasonId={seasonId} />
      <AttributeEditor seasonId={seasonId} houseguests={houseguests} />

      <section className="space-y-2 rounded-lg border border-[var(--line)] p-3">
        <h4 className="text-sm font-semibold">Force Nomination</h4>
        <div className="grid gap-2 md:grid-cols-4">
          <select
            value={forceHoH}
            onChange={(event) => setForceHoH(Number(event.target.value))}
            className="rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1 text-sm"
          >
            {houseguests.map((houseguest) => (
              <option key={houseguest.id} value={houseguest.id}>
                HoH: {houseguest.name}
              </option>
            ))}
          </select>
          <select
            value={forceNomineeA}
            onChange={(event) => setForceNomineeA(Number(event.target.value))}
            className="rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1 text-sm"
          >
            {houseguests.map((houseguest) => (
              <option key={houseguest.id} value={houseguest.id}>
                Nom A: {houseguest.name}
              </option>
            ))}
          </select>
          <select
            value={forceNomineeB}
            onChange={(event) => setForceNomineeB(Number(event.target.value))}
            className="rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1 text-sm"
          >
            {houseguests.map((houseguest) => (
              <option key={houseguest.id} value={houseguest.id}>
                Nom B: {houseguest.name}
              </option>
            ))}
          </select>
          <button
            type="button"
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
            className="rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1 text-sm"
          />
          <button
            type="button"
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
            value={adjustHouseguestId}
            onChange={(event) => setAdjustHouseguestId(Number(event.target.value))}
            className="rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1 text-sm"
          >
            {houseguests.map((houseguest) => (
              <option key={houseguest.id} value={houseguest.id}>
                {houseguest.name}
              </option>
            ))}
          </select>
          <select
            value={adjustCategory}
            onChange={(event) => setAdjustCategory(event.target.value)}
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
            onChange={(event) => setAdjustMagnitude(Number(event.target.value))}
            className="rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1 text-sm"
          />
          <button
            type="button"
            className="rounded border border-[var(--accent-gold)] px-2 py-1 text-sm text-[var(--accent-gold)]"
            onClick={() => void applyAdjustProbability()}
          >
            Apply
          </button>
        </div>
      </section>
      {status && <p className="panel-subtle">{status}</p>}
    </div>
  );
}
