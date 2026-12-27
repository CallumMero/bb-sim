import { useMemo } from "react";

import { AttributeBar } from "./AttributeBar";
import type { Houseguest, Relationship } from "../../types/simulation";
import { archetypeLabel } from "../../utils/format";

interface ProfileModalProps {
  open: boolean;
  houseguest: Houseguest | null;
  relationships: Relationship[];
  houseguestNameById?: Record<number, string>;
  onClose: () => void;
}

export function ProfileModal({
  open,
  houseguest,
  relationships,
  houseguestNameById,
  onClose,
}: ProfileModalProps) {
  const relationshipRows = useMemo(() => {
    if (houseguest === null) {
      return [];
    }
    return relationships
      .filter((relationship) => relationship.houseguest_a_id === houseguest.id)
      .sort((left, right) => right.trust - left.trust);
  }, [houseguest, relationships]);

  if (!open || houseguest === null) {
    return null;
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
      <div className="card-shell soft-scrollbar max-h-[88vh] w-full max-w-3xl overflow-y-auto p-5">
        <div className="mb-4 flex items-start justify-between gap-4">
          <div>
            <h3 className="text-2xl font-semibold">{houseguest.name}</h3>
            <p className="panel-subtle">
              {houseguest.age} | {houseguest.hometown} | {houseguest.occupation}
            </p>
            <p className="panel-subtle">
              Casting label: {archetypeLabel(houseguest.archetype)}
              {houseguest.secondary_archetype && (
                <span> | Current secondary match: {archetypeLabel(houseguest.secondary_archetype)}</span>
              )}
            </p>
          </div>
          <button
            type="button"
            className="rounded border border-[var(--line)] px-2 py-1 text-sm text-[var(--text-muted)] hover:text-[var(--text-main)]"
            onClick={onClose}
          >
            Close
          </button>
        </div>

        <section className="mb-5">
          <h4 className="panel-title mb-2">Attributes</h4>
          <div className="grid gap-2 md:grid-cols-2">
            {Object.entries(houseguest.attributes).map(([name, value]) => (
              <AttributeBar key={name} label={name} value={Number(value.effective_value)} />
            ))}
          </div>
        </section>

        <section className="mb-5">
          <h4 className="panel-title mb-2">Personality Drift</h4>
          <div className="grid gap-2 md:grid-cols-3">
            <div className="rounded-lg border border-[var(--line)] bg-[rgba(35,42,56,0.55)] p-2 text-sm">
              <p className="panel-subtle">Net Drift</p>
              <p>{houseguest.drift_total_delta.toFixed(2)}</p>
            </div>
            <div className="rounded-lg border border-[var(--line)] bg-[rgba(35,42,56,0.55)] p-2 text-sm">
              <p className="panel-subtle">Total Magnitude</p>
              <p>{houseguest.drift_total_magnitude.toFixed(2)}</p>
            </div>
            <div className="rounded-lg border border-[var(--line)] bg-[rgba(35,42,56,0.55)] p-2 text-sm">
              <p className="panel-subtle">Last Week Shift</p>
              <p>
                W{houseguest.drift_last_week ?? "-"} | {houseguest.drift_last_week_magnitude.toFixed(2)}
              </p>
            </div>
          </div>
        </section>

        <section>
          <h4 className="panel-title mb-2">3-Scale Relationships</h4>
          <div className="space-y-2">
            {relationshipRows.map((relationship) => (
              <div
                key={`${relationship.houseguest_a_id}-${relationship.houseguest_b_id}`}
                className="rounded-lg border border-[var(--line)] bg-[rgba(35,42,56,0.55)] p-2 text-sm"
              >
                <p className="panel-subtle">
                  Target: {houseguestNameById?.[relationship.houseguest_b_id] ?? `HG #${relationship.houseguest_b_id}`}
                </p>
                <p>Personal: {relationship.personal_affinity.toFixed(1)}</p>
                <p>Strategic: {relationship.strategic_assessment.toFixed(1)}</p>
                <p>Trust: {relationship.trust.toFixed(1)}</p>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
