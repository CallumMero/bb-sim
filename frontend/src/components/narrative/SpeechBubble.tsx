interface SpeechBubbleProps {
  speaker: string;
  text: string;
  tag?: string;
}

export function SpeechBubble({ speaker, text, tag }: SpeechBubbleProps) {
  return (
    <article className="rounded-xl border border-[var(--line)] bg-[rgba(35,42,56,0.65)] p-3">
      <p className="text-xs font-semibold uppercase tracking-[0.08em] text-[var(--accent-cyan)]">
        {speaker} {tag ? `| ${tag}` : ""}
      </p>
      <p className="mt-1 text-sm text-[var(--text-main)]">{text}</p>
    </article>
  );
}
