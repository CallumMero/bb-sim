# Domain documentation

BB-Sim is one game context, with backend and frontend implementations. Read [current state](../current-state.md), [release scope](../release-scope.md) and relevant records under `docs/decisions/` before changing mechanics or state. The root workspace's MEMORY.md supplies dated history; newer source/evidence supersedes old status claims.

If `CONTEXT.md`, `CONTEXT-MAP.md` or additional `docs/adr/` records are introduced, read the relevant material too. Their absence does not block routine work or require creating another glossary.

Use the established terms: houseguest, season, week, HoH, nominee, veto, eviction, jury, universe, reveal cursor and producer intervention. Engine computation and audience reveal are distinct. A season-local houseguest identity is distinct from a global returning identity. Surface conflicts with selected release decisions; do not silently redefine a mechanic through a code change.
