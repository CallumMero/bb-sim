import type { Relationship } from "../../types/simulation";

interface RelationshipDetailProps {
  relationship: Relationship | null;
  houseguestNameById?: Record<number, string>;
  onClose: () => void;
}

function displayName(houseguestId: number, houseguestNameById?: Record<number, string>): string {
  return houseguestNameById?.[houseguestId] ?? `HG ${houseguestId}`;
}

export function RelationshipDetail({
  relationship,
  houseguestNameById,
  onClose,
}: RelationshipDetailProps) {
  if (relationship === null) {
    return null;
  }
  return (
    <div className="absolute bottom-2 right-2 z-20 max-w-xs rounded-lg border border-[var(--line)] bg-[rgba(26,31,43,0.95)] p-3 text-sm">
      <div className="mb-2 flex items-center justify-between">
        <p className="font-semibold">Relationship Detail</p>
        <button type="button" onClick={onClose} className="text-xs text-[var(--text-muted)]">
          close
        </button>
      </div>
      <p>A: {displayName(relationship.houseguest_a_id, houseguestNameById)}</p>
      <p>B: {displayName(relationship.houseguest_b_id, houseguestNameById)}</p>
      <p>Personal: {relationship.personal_affinity.toFixed(1)}</p>
      <p>Strategic: {relationship.strategic_assessment.toFixed(1)}</p>
      <p>Trust: {relationship.trust.toFixed(1)}</p>
    </div>
  );
}
