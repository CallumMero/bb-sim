> Historical plan: retained for rationale and earlier implementation detail. For current status and release obligations, use [current state](current-state.md), [release scope](release-scope.md) and the [completion checklist](product-completion-checklist.md). Old checkmarks and counts are not current acceptance evidence.

# Alliance Redesign Plan: Real Alliances with Stability

*Senior plan. Date: 2026-06-13. Driven by Cal's direction. Status: awaiting design sign-off before build.*

## End goal

Alliances that behave like real Big Brother. A houseguest can belong to several alliances at once, which makes them more powerful but more exposed and therefore a bigger threat. Alliances range from tight duos to large groups. Every alliance has a visible stability that rises with member loyalty and falls with size, and that stability drives how likely the alliance is to crack, leak, or betray. This also feeds the alliance storytelling built in Phase 2, which is currently dormant because the engine only ever forms pairs.

## What already exists (so we build on it, not over it)

The alliance model already supports variable size (`member_ids` is a list with a `size` property) and already tracks `strength`, `secrecy`, `integrity`, and `fracture_risk`. Every houseguest already has a `loyalty` attribute. The gaps are: formation only ever creates 2-person alliances; there is no single user-facing stability metric; multiple-alliance membership is not tracked as a threat factor; and none of this reaches the narrative layer.

## Proposed design (defaults I will use unless you steer otherwise)

**Variable-size formation.** Formation can create alliances from 2 up to a cap, with larger groups forming less often. Size is chosen from house dynamics (shared trust and compatible archetypes among the candidate members). Proposed cap: the smaller of 6 or about half the house.

**Multiple memberships.** A houseguest can belong to several alliances at once, up to a cap (proposed: 3). Each additional alliance a person is in adds to their threat heat: the "spider in the web" is powerful but a target. Proposed: a moderate, capped bump per extra alliance.

**Stability score (0-100) per alliance.** Computed from three inputs:
- Size: smaller is more stable; each extra member lowers the ceiling.
- Member loyalty: the average (and the weakest link) of members' loyalty attribute raises stability. A duo of two high-loyalty members can approach the top of the scale.
- Intra-alliance trust: how much the members actually trust each other lifts stability.
A six-person group of mixed loyalty sits low; a loyal duo sits very high. This is exactly the "naturally larger the group, less stable; loyal duos incredibly stable" behavior you described.

**Stability drives outcomes.** Low stability raises the existing fracture, exposure, and betrayal probabilities; high stability suppresses them. Stability shifts over the season as members are nominated, vote against each other, or pile into competing alliances.

**Stability reaches the story.** Stability, size, and loyalty are exposed as signals to the Phase 2 alliance and betrayal narrative categories, so the recap can say "a rock-solid duo" versus "a shaky six on the verge of collapse." This is what brings the dormant alliance category to life.

## Decisions (locked 2026-06-13)

1. **Stability is loyalty + size + trust.** Smaller groups and higher member loyalty and higher mutual trust all raise stability.
2. **Multiple memberships raise threat moderately and capped.** Being in several alliances marks you as a target without the threat snowballing.
3. **Caps: up to 6 members per alliance, up to 3 alliances per person.**
4. **Stability drives outcomes.** Low stability actively raises the odds an alliance cracks, leaks, or betrays; it is not just a label.

## Grounding note (from the code)

`form_alliance` already accepts any-size member lists and `check_alliance_formation_probability` already loops group sizes 2 to 5. The reason only duos appear is that forming a trio+ requires every pair to clear a trust threshold at once, which is combinatorially rare. So the work is: add a stability metric, relax/scale the larger-group gate so trios through sixes form sometimes, enforce the per-person cap, raise the size ceiling to 6, then wire stability and over-extension into threat, fracture/leak odds, and narration.

## Rough build shape (once the design is signed off)

Model and storage gain a stability field and a per-houseguest alliance-count signal; formation logic learns to build variable-size groups and to let people join multiple alliances; a stability calculation is added and wired into the fracture/exposure/betrayal and threat-heat systems; the new signals are exposed to the narrative context; tests and QA throughout. Built in small, QA-verified passes like Phase 2, not one big drop.

## Definition of done

Real seasons form a believable mix of duos and larger alliances; people hold multiple memberships and carry more threat for it; each alliance shows a stability that tracks size and loyalty as described; unstable alliances visibly fracture and leak more; and the alliance and betrayal recap lines reflect all of it. Verified by QA.
