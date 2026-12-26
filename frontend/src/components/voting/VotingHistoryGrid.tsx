import type { Houseguest, VotingHistory, VotingWeek } from "../../types/simulation";

interface VotingHistoryGridProps {
  history: VotingHistory | null;
  houseguests: Houseguest[];
}

interface Cell {
  text: string;
  tone: string;
  title?: string;
}

const TONE = {
  hoh: "bg-[rgba(243,181,67,0.14)] text-[var(--accent-gold)] font-semibold",
  block: "text-[var(--text-muted)] italic",
  evicted: "bg-[rgba(242,95,92,0.2)] text-[var(--accent-rose)] font-semibold",
  withHouse: "text-[var(--text-main)]",
  againstHouse: "bg-[rgba(46,196,182,0.14)] text-[var(--accent-cyan)]",
  quiet: "text-[var(--text-muted)]",
  gone: "bg-[rgba(17,20,26,0.55)]",
} as const;

/** First names, falling back to the full name when two people share one. */
function shortNames(houseguests: Houseguest[]): Map<number, string> {
  const first = (name: string): string => name.split(" ")[0];
  const counts = new Map<string, number>();
  for (const { name } of houseguests) {
    counts.set(first(name), (counts.get(first(name)) ?? 0) + 1);
  }
  return new Map(houseguests.map(({ id, name }) => [id, counts.get(first(name)) === 1 ? first(name) : name]));
}

/** Best result first: whoever is still playing, then the most recently evicted. */
function inFinishOrder(houseguests: Houseguest[]): Houseguest[] {
  return [...houseguests].sort(
    (left, right) => (left.finish_position ?? 0) - (right.finish_position ?? 0) || left.id - right.id,
  );
}

function weekCell(week: VotingWeek, person: Houseguest, nameOf: (id: number) => string): Cell {
  if (person.eviction_week !== null && person.eviction_week < week.week_number) {
    return { text: "", tone: TONE.gone };
  }
  const vote = week.votes.find((ballot) => ballot.voter_id === person.id);
  if (person.id === week.hoh_id) {
    const choice = week.tiebreak_vote_id ?? vote?.voted_to_evict_id ?? null;
    if (choice === null) {
      return { text: "HoH", tone: TONE.hoh };
    }
    const reason = week.tiebreak_vote_id !== null ? "broke the tie" : "cast the only vote";
    return { text: `HoH: ${nameOf(choice)}`, tone: TONE.hoh, title: `${person.name} ${reason} to evict ${nameOf(choice)}` };
  }
  if (person.id === week.evicted_id) {
    return { text: "Evicted", tone: TONE.evicted };
  }
  if (week.nominee_ids.includes(person.id)) {
    return { text: "On block", tone: TONE.block };
  }
  if (vote !== undefined) {
    const against = week.evicted_id !== null && vote.voted_to_evict_id !== week.evicted_id;
    return {
      text: nameOf(vote.voted_to_evict_id),
      tone: against ? TONE.againstHouse : TONE.withHouse,
      title: `${person.name} voted to evict ${nameOf(vote.voted_to_evict_id)}`,
    };
  }
  return { text: "–", tone: TONE.quiet, title: "No vote yet" };
}

function juryCell(jury: NonNullable<VotingHistory["jury"]>, person: Houseguest, nameOf: (id: number) => string): Cell {
  const vote = jury.votes.find((ballot) => ballot.juror_id === person.id);
  if (vote !== undefined) {
    return {
      text: nameOf(vote.voted_for_id),
      tone: TONE.withHouse,
      title: `${person.name} voted for ${nameOf(vote.voted_for_id)} to win`,
    };
  }
  if (person.status === "active") {
    const count = jury.votes.filter((ballot) => ballot.voted_for_id === person.id).length;
    const votes = `${count} ${count === 1 ? "vote" : "votes"}`;
    return person.id === jury.winner_id
      ? { text: `Winner, ${votes}`, tone: TONE.hoh }
      : { text: jury.winner_id === null ? votes : `Runner up, ${votes}`, tone: TONE.quiet };
  }
  return person.status === "jury" ? { text: "–", tone: TONE.quiet, title: "Not read yet" } : { text: "", tone: TONE.gone };
}

/** "5 to 2", counting only the house's own ballots. */
function tally(week: VotingWeek): string {
  if (week.evicted_id === null || week.votes.length === 0) {
    return "–";
  }
  const toEvict = week.votes.filter((ballot) => ballot.voted_to_evict_id === week.evicted_id).length;
  return `${toEvict} to ${week.votes.length - toEvict}${week.tiebreak_vote_id !== null ? ", tie" : ""}`;
}

export function VotingHistoryGrid({ history, houseguests }: VotingHistoryGridProps) {
  if (history === null || history.weeks.length === 0) {
    return <p className="panel-subtle">No votes yet. They show up here after the first eviction.</p>;
  }
  const names = shortNames(houseguests);
  const nameOf = (id: number): string => names.get(id) ?? "Unknown";
  const { weeks, jury } = history;
  const cellClass = "whitespace-nowrap border-b border-l border-[var(--line)] px-2 py-2 text-center";
  const stickyClass = "sticky left-0 z-10 border-b border-[var(--line)] bg-[var(--bg-panel)] px-3 py-2 text-left";

  return (
    <section className="space-y-3">
      <div>
        <h2 className="panel-title">Voting History</h2>
        <p className="panel-subtle">Each name is who that person voted to evict that week. In the jury column, it is who they voted for to win.</p>
      </div>
      <div className="soft-scrollbar overflow-x-auto rounded-lg border border-[var(--line)]" tabIndex={0} role="region" aria-label="Voting history">
        <table className="w-full border-separate border-spacing-0 text-xs">
          <thead>
            <tr>
              <th scope="col" className={stickyClass}>Houseguest</th>
              {weeks.map((week) => (
                <th key={week.week_number} scope="col" className={cellClass}>Wk {week.week_number}</th>
              ))}
              {jury !== null && <th scope="col" className={cellClass}>Jury vote</th>}
            </tr>
          </thead>
          <tbody>
            {inFinishOrder(houseguests).map((person) => (
              <tr key={person.id}>
                <th scope="row" className={`${stickyClass} whitespace-nowrap font-semibold`} title={person.name}>
                  {nameOf(person.id)}
                </th>
                {weeks.map((week) => {
                  const cell = weekCell(week, person, nameOf);
                  return (
                    <td key={week.week_number} className={`${cellClass} ${cell.tone}`} title={cell.title}>{cell.text}</td>
                  );
                })}
                {jury !== null && (() => {
                  const cell = juryCell(jury, person, nameOf);
                  return <td className={`${cellClass} ${cell.tone}`} title={cell.title}>{cell.text}</td>;
                })()}
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row" className={stickyClass}>Evicted</th>
              {weeks.map((week) => (
                <td key={week.week_number} className={cellClass}>
                  <span className="block font-semibold">{week.evicted_id === null ? "–" : nameOf(week.evicted_id)}</span>
                  <span className="text-[var(--text-muted)]">{tally(week)}</span>
                </td>
              ))}
              {jury !== null && (
                <td className={cellClass}>
                  {jury.winner_id === null ? "–" : <span className="font-semibold">{nameOf(jury.winner_id)} wins</span>}
                </td>
              )}
            </tr>
          </tfoot>
        </table>
      </div>
      <p className="panel-subtle">
        <span className="text-[var(--accent-cyan)]">Teal</span> means the vote went against the person who left.{" "}
        <span className="text-[var(--accent-gold)]">Gold</span> is that week's HoH, with a name when they broke a tie or cast the only vote. "Tie" means the HoH decided it.
      </p>
    </section>
  );
}
