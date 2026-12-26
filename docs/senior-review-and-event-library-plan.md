> Historical plan: retained for rationale and earlier implementation detail. For current status and release obligations, use [current state](current-state.md), [release scope](release-scope.md) and the [completion checklist](product-completion-checklist.md). Old checkmarks and counts are not current acceptance evidence.

# Senior Review and Build Plan: The Event Library Pivot

*Prepared as lead/senior developer. Inputs: a code review of the event/narrative subsystem, a roadmap/docs review against the pivot, and a competitor reference pass. Date: 2026-06-13.*

---

## Bottom line up front

The pivot is the right call, and most of it already exists. The condition-triggered event engine you want was built in Sections 46 and 47. It already supports conditions, priority tiers, cooldowns, tags, continuity references, and per-template state hooks. The "AI" track you want gone (Section 32) is three empty files and one unused dependency. So this is not a rebuild. It is a decommission, a hardening pass, and then a content effort.

**The one judgment I want you to internalize before we write a single new event:** at scale, variety does not come from writing the outcome a hundred different ways. It comes from the engine being able to *tell a hundred different situations apart*. Right now the engine can only distinguish roughly 18 situational signals. If we start mass-authoring on that foundation, we will produce hundreds of templates that are really just paraphrases of the same six moments, and seasons will still feel samey. So the correct order is: widen what the engine can *notice* first, build the tools that keep authoring honest, and only then write the hundreds. I am explicitly recommending we do **not** start bulk authoring yet.

---

## Where the project actually stands

The engine half of your vision is done and tested. A narrative beat fires by gathering the real numbers the simulation just produced (win probability, vote margin, emotional tone, who left last week), matching those against a template's `conditions`, and rendering the winning template's text with the values substituted in. Selection respects three tiers (`specific` > `standard` > `fallback`), per-template and per-tag cooldowns, and a freshness penalty so the same line does not repeat. That is a genuinely good base, better than most games in this genre have.

The content half is thin: **35 templates across six categories**, about six per category. That is a skeleton, not a library.

The LLM track never started. `narrative_llm.py`, `prompts.py`, and `client.py` are all zero bytes. `openai>=1.0.0` installs anyway and is never imported. The roadmap still lists "build LLM narrative next" as active near-term direction in `docs/current-state.md`, which directly contradicts where we are going. That stale instruction is the single most dangerous thing in the docs right now, because it reads as the plan.

One useful safety property fell out of the review: the `state_changes` field on events (things like `threat_heat_spike`) is currently **inert**. The values are parsed and summarized, then the only caller discards them and keeps just the text. That means flavor text cannot currently desync from the math, which is exactly the property you asked for ("narrative explains the numbers, it does not drive them"). We should keep it that way on purpose, not by accident.

---

## What comparable games teach us

I looked at the sims that live or die on this exact mechanic.

**BrantSteele (Hunger Games / Survivor / BB simulators)** is the closest cousin and the clearest cautionary tale. Its whole appeal is a large flat pool of authored events firing against simple conditions (who is alive, day vs night, a relationship flag). What works: sheer volume creates surprise. What fails: selection is close to uniform random with no memory, so the story feels disjointed and repetition is obvious once you have watched a few runs. **Our edge over BrantSteele is causality and memory.** Our events are tied to the actual probability outcome and we already have continuity references and cooldowns. We should lean hard into that difference rather than copying their flat random pool.

**Crusader Kings (2 and 3)** runs a massive conditional event library with weighted triggering and event chains. What works: events gated by character traits and relationships feel personal, and chains let one event set up another into a small arc. What fails: "event spam" and fatigue when common events fire too often. The lesson is twofold. Gate events on rich character state (our archetypes and attributes are the equivalent of CK traits, and we barely use them yet), and invest in chains/arcs for the premium feel. This maps directly onto the engine review's top finding.

**Football Manager and Out of the Park Baseball commentary engines** are the purest version of your stated goal: text that explains what the simulated numbers did. What works: commentary keyed to magnitude (a blowout reads differently from a nail-biter) and to context (rivalry, stakes). What fails, and it is the number-one complaint about both games for twenty years: **repetition**. The takeaway is blunt. A commentary layer needs large pools and active anti-repetition tooling or players notice the seams fast. We have the anti-repetition primitives; we need the pools and the tooling.

**RimWorld's "AI storyteller"** adds one idea the others lack: a pacing director that modulates event intensity based on recent history, so drama has rhythm instead of firing flat. Worth borrowing later as a light layer so big beats (blindsides, betrayals) space out and escalate toward the finale.

**Total Extreme Wrestling** shows the ceiling: multi-week storylines driven by stats and relationships. That is what our continuity references could grow into (a showmance or a rivalry tracked across weeks), and it is the difference between "a recap" and "a season with a story."

The recurring UI lesson across all of them: the dense ones (FM, OOTP) overwhelm, the clean one (BrantSteele) reads like a broadcast. For a spectator product, **the story is the interface and the numbers are the drill-down**, never both on screen at once. More on that below.

---

## The real constraint, stated plainly

You cannot author hundreds of genuinely distinct events on roughly 18 situational signals. You will get paraphrases. Distinctness is a function of how finely the engine can describe the moment it is narrating. So the gating work is **widening the engine's vocabulary of situations**, then giving authors tools to prove their events actually fire and actually differ. Content comes after that, and goes fast once the foundation is right.

---

## Risks in the current engine (from the code review)

Distilled and prioritized. These are the things that bite specifically *because* we are about to 10x the content.

**Must fix before authoring at scale (P0):**

- **No guardrails on author mistakes.** A typo in a condition key (`is_blindside` when no such key exists) silently never fires. A typo in a text variable (`{winner_archtype}`) silently renders the word "Unknown" in production. At 35 templates a human catches these. At 400 they rot invisibly. We need the loader to reject unknown condition keys and unknown text variables per category.
- **Cross-season state bleed.** The per-season usage tracker is never reset between seasons in real runs (only in tests). Over a long-lived universe, templates used in Season 1 stay "stale" forever, quietly skewing selection in Season 5. Needs a per-season reset wired into season start.
- **Validation runs on every line.** The full library is re-validated on every narrative beat. Harmless at 35 templates, wrong at 400. Validate once at startup, loudly.

**Required during the first content sprint (P1):**

- **Expand the condition vocabulary** with the high-value signals the engine computes but does not expose to events: threat heat, jury phase / house size, archetype of the winner/evictee/HoH, nomination history (former nominee, times on the block), veteran vs rookie, prior-season history. This is the single biggest lever on variety.
- **Add dedicated categories for the moments that currently have none:** betrayal, alliance formation, and twists are real event types the sim emits but they all collapse into generic "social" text today. These are the most dramatic beats in the show and they are narratively invisible.

**Before the library passes ~200 templates (P2):** wire the existing JSON schema for structural validation, add a condition-coverage report (so no common game state has only one possible line), enforce continuity references, and make an explicit, documented decision to keep `state_changes` inert (recommended) or to wire them up behind a strict allowlist.

---

## Roadmap cleanup (from the docs review)

The LLM decision needs to be made visible and permanent in the docs, or a future session rebuilds the dead track. Concretely:

- Rewrite the "near-term direction" in `docs/current-state.md` immediately. It currently says to build LLM narrative next.
- Record this as a one-paragraph decision entry so the intent survives.
- Annotate or archive the roadmap's Phase 6 / Section 11.2 / Section 32 passages the way Section 32 was already marked "intentionally omitted." The roadmap still reads as if LLM is coming.
- Remove `openai>=1.0.0` from `backend/requirements.txt` and the empty `backend/app/llm/` stubs. Keep a clean, documented seam so an *optional* flavor pass could be added one day, but nothing required to run. This satisfies your "no LLM required" rule without painting us into a corner.

No part of the docs blocks a future player-controlled houseguest. Player mode is a single future bullet, unspecced. The engine treats every houseguest identically regardless of who makes the decision, so our event work stays valid whether a human or the sim chose the move. We keep that property and build nothing for it now.

---

## The plan

**Phase 0: Decommission and document (small).** Remove the dead LLM stubs and dependency. Fix `current-state.md`, annotate the roadmap, write the decision record. Net effect: the repo stops lying about its own direction.

**Phase 1: Harden the engine for scale (the P0s).** Author-mistake guardrails, per-season state reset, startup-only validation. This is the safety net that makes mass authoring survivable.

**Phase 2: Widen what the engine can notice (the P1 vocabulary).** Expose threat heat, archetypes, jury phase, nomination history, veteran status to the condition layer. Add betrayal / alliance / twist categories. This is what converts "hundreds of paraphrases" into "hundreds of distinct moments."

**Phase 3: Authoring tooling.** A render-preview command (give it a situation, see which template fires and what it reads like), a coverage report (every common situation has several eligible lines across tiers), duplicate detection, and schema enforcement. This is what lets us, or you, write content quickly and safely.

**Phase 4: Author content in waves.** Only now. Target taxonomy below. Write in passes by category, run coverage after each pass, watch a few full seasons end to end and read the recaps as a viewer would.

**Phase 5 (premium, later): arcs and pacing.** Grow continuity references into tracked multi-week threads (showmance, rivalry, a redemption arc) and add a light pacing sense so the big beats breathe and build toward finale. This is the difference between a recap generator and a season with a story.

---

## What "hundreds" should mean, concretely

A workable target that produces real variety rather than bulk:

| Category | Target templates | Notes |
|---|---|---|
| Competition | 45 | split by magnitude (blowout/clean/close/upset) x archetype x stakes |
| Nomination | 40 | strategic / revenge / alliance / pawn x history |
| Veto ceremony | 30 | used / not used / self-save / backdoor |
| Eviction | 40 | unanimous / landslide / close / blindside x jury phase |
| Social | 45 | argument / bonding / neutral x relationship state |
| Diary room | 50 | per archetype x emotional tone |
| Betrayal (new) | 30 | within-alliance, trust collapse |
| Alliance (new) | 25 | formation, expansion, fracture |
| Twist (new) | 20 | per twist type |
| Jury / finale (new) | 25 | speeches, votes, crowning |
| **Total** | **~350** | genuine "hundreds," distinct by construction |

That number is reachable in a few authoring waves once Phases 1 to 3 are in, and every one of those templates is keyed to a situation the engine can actually distinguish.

---

## UI and "don't make it cluttered"

For a spectator product, the design rule is **broadcast first, box score on demand**. The default view is a clean, readable recap feed: the week's story as narrative beats, the way BrantSteele reads like a broadcast rather than the way FM buries you in panels. The underlying numbers (the probabilities, the relationship deltas, the threat heat that *caused* each beat) live one click away on each event, not on the main surface. This fits your premise exactly: the story is what the viewer sees, the math is what they can open up to verify. It also keeps the door open for player mode later without redesigning the spectator surface.

---

## Open calls (my recommendation on each, since you asked me to decide)

1. **Delete the LLM track fully, or keep an optional seam?** Recommendation: delete the dead code and the dependency, keep a clean documented extension point. Not required to run, not carried as dead weight.
2. **Author content myself, or build the tooling so you can author fast?** Recommendation: I build Phases 1 to 3 and seed each category, then you and I split authoring with the preview tool doing the safety-checking. Authoring voice matters for tone, and that is partly yours.
3. **Backgrounds and "Big Brother Legacy" branding.** Recommendation: park both until after Phase 2. Backgrounds are blocked on assets from you anyway, and branding copy is cheap to do last.

---

## Recommended immediate next step

Execute Phase 0 and Phase 1 in one focused pass: remove the dead LLM weight, fix the docs so the project stops pointing at the wrong future, and land the three engine guardrails that make scaling safe. That is bounded, low-risk, ships value immediately, and unblocks everything after it. I can start there on your word.
