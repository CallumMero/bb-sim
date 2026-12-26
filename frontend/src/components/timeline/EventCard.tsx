import { useState } from "react";

import type { StoryBeat } from "../../types/simulation";

interface EventCardProps {
  beat: StoryBeat;
}

/** One story beat: what happened, who said what about it, and the facts on request. */
export function EventCard({ beat }: EventCardProps) {
  const [open, setOpen] = useState(false);
  const detailsId = `beat-${beat.event_id}-details`;
  const roles = beat.participants.filter((person) => person.role !== "Competitor" && person.role !== "Houseguest");
  const hasDetails = beat.details.length > 0;

  return (
    <article className="rounded-lg border border-[var(--line)] bg-[rgba(24,29,41,0.6)] px-3 py-2">
      <header className="flex flex-wrap items-baseline justify-between gap-x-3">
        <h4 className="text-sm font-semibold">{beat.title}</h4>
        <p className="panel-subtle">Day {beat.day_number}</p>
      </header>
      <p className="mt-1 text-sm">{beat.summary}</p>
      {roles.length > 0 && (
        <ul className="mt-1 flex flex-wrap gap-x-3 text-xs text-[var(--text-muted)]">
          {roles.map((person) => (
            <li key={person.id}>
              {person.role}: <span className="text-[var(--text-main)]">{person.name}</span>
            </li>
          ))}
        </ul>
      )}
      {beat.narration.map((line, index) =>
        line.speaker !== null ? (
          <blockquote key={index} className="mt-2 border-l-2 border-[var(--accent-gold)] pl-3 text-sm">
            <p>“{line.text}”</p>
            <footer className="text-xs text-[var(--accent-cyan)]">{line.speaker}, in the diary room</footer>
          </blockquote>
        ) : (
          <p key={index} className="mt-2 text-sm text-[var(--text-muted)]">
            {line.text}
          </p>
        ),
      )}
      {hasDetails && (
        <button
          type="button"
          aria-expanded={open}
          aria-controls={detailsId}
          onClick={() => setOpen((current) => !current)}
          className="mt-2 text-xs text-[var(--accent-cyan)] hover:underline"
        >
          {open ? "Hide details" : "Details"}
        </button>
      )}
      {hasDetails && open && (
        <dl id={detailsId} className="mt-1 space-y-1 text-xs">
          {beat.details.map((detail) => (
            <div key={detail.label} className="flex flex-wrap gap-x-2">
              <dt className="text-[var(--text-muted)]">{detail.label}:</dt>
              <dd>{detail.value}</dd>
            </div>
          ))}
        </dl>
      )}
    </article>
  );
}
