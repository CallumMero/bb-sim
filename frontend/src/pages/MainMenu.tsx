import { Link } from "react-router-dom";

import logo from "../assets/artwork/big_brother_simulation_logo_minimal_fixed.svg";
import { CinematicBackdrop } from "../components/layout/CinematicBackdrop";

function MenuButton({ to, label, subtitle }: { to: string; label: string; subtitle: string }) {
  return (
    <Link
      to={to}
      className="group rounded-2xl border border-[var(--line)] bg-[rgba(24,29,41,0.6)] px-5 py-4 text-left transition hover:border-[var(--accent-gold)] hover:bg-[rgba(36,43,58,0.72)]"
    >
      <p className="text-lg font-semibold text-[var(--text-main)]">{label}</p>
      <p className="text-sm text-[var(--text-muted)] transition group-hover:text-[var(--text-main)]">{subtitle}</p>
    </Link>
  );
}

export function MainMenuPage() {
  return (
    <main className="relative isolate flex min-h-screen items-center justify-center overflow-hidden px-4">
      <CinematicBackdrop />
      <section className="grid w-full max-w-6xl gap-4 rounded-3xl border border-[var(--line)] bg-[rgba(15,19,29,0.58)] p-6 backdrop-blur-md lg:grid-cols-[1.1fr_1fr]">
        <div className="space-y-4">
          <img src={logo} alt="Big Brother Simulation" className="w-full max-w-[520px]" />
          <p className="max-w-xl text-sm text-[var(--text-muted)]">
            Choose your path: start a brand-new season, revisit the universe history, or jump back into an active game.
          </p>
        </div>
        <div className="grid gap-3">
          <MenuButton
            to="/new-season"
            label="Play New Season"
            subtitle="Set cast size, edit houseguest names, and begin the next season."
          />
          <MenuButton
            to="/history"
            label="Big Brother Legacy"
            subtitle="Explore season history, winners, houseguest profiles, and universe records."
          />
          <MenuButton
            to="/load-season"
            label="Load Active Season"
            subtitle="Resume a currently active playthrough from your latest week."
          />
          <Link
            to="/"
            className="mt-1 rounded-xl border border-[var(--line)] px-3 py-2 text-center text-xs tracking-[0.18em] text-[var(--text-muted)] transition hover:text-[var(--text-main)]"
          >
            BACK TO TITLE
          </Link>
        </div>
      </section>
    </main>
  );
}

