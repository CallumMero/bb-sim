interface PacingButtonsProps {
  disabled: boolean;
  skipCount: number;
  onNextEvent: () => void;
  onNextCompetition: () => void;
  onNextCeremony: () => void;
  onEndDay: () => void;
  onEndWeek: () => void;
  onSkipWeeks: () => void;
  onEndSeason: () => void;
}

function ControlButton({
  label,
  onClick,
  disabled,
}: {
  label: string;
  onClick: () => void;
  disabled: boolean;
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className="rounded-md border border-[var(--line)] bg-[rgba(35,42,56,0.7)] px-2 py-1 text-xs font-semibold text-[var(--text-main)] transition hover:border-[var(--accent-gold)] disabled:opacity-45"
    >
      {label}
    </button>
  );
}

export function PacingButtons(props: PacingButtonsProps) {
  return (
    <div className="flex flex-wrap gap-2">
      <ControlButton label="Next Event" onClick={props.onNextEvent} disabled={props.disabled} />
      <ControlButton label="Next Comp" onClick={props.onNextCompetition} disabled={props.disabled} />
      <ControlButton label="Next Ceremony" onClick={props.onNextCeremony} disabled={props.disabled} />
      <ControlButton label="End Day" onClick={props.onEndDay} disabled={props.disabled} />
      <ControlButton label="End Week" onClick={props.onEndWeek} disabled={props.disabled} />
      <ControlButton label={`Skip ${props.skipCount} ${props.skipCount === 1 ? "Week" : "Weeks"}`} onClick={props.onSkipWeeks} disabled={props.disabled} />
      <ControlButton label="End Season" onClick={props.onEndSeason} disabled={props.disabled} />
    </div>
  );
}
