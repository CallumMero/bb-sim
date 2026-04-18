import { Link } from "react-router-dom";

import logo from "../assets/artwork/big_brother_simulation_logo_minimal_fixed.svg";
import { CinematicBackdrop } from "../components/layout/CinematicBackdrop";

export function TitleScreenPage() {
  return (
    <main className="relative isolate flex min-h-screen items-center justify-center overflow-hidden px-4">
      <CinematicBackdrop />
      <section className="flex w-full max-w-5xl flex-col items-center gap-8 rounded-3xl border border-[var(--line)] bg-[rgba(15,19,29,0.52)] px-6 py-12 backdrop-blur-md">
        <img
          src={logo}
          alt="Big Brother Simulation"
          className="w-full max-w-[820px] drop-shadow-[0_22px_40px_rgba(0,0,0,0.55)]"
        />
        <Link
          to="/menu"
          className="bb-continue text-xs tracking-[0.22em] text-[var(--text-muted)] transition hover:text-[var(--accent-gold)]"
        >
          CLICK TO CONTINUE
        </Link>
      </section>
    </main>
  );
}

