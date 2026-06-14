# eventkit — Event Template Authoring Toolkit

Run every command from the repo root with `PYTHONPATH=. python scripts/eventkit.py <subcommand>`.

---

## 1. `validate`

Runs two checks in sequence:

1. JSON schema validation of every `data/events/**/*.json` file against `data/events/_schema.json`.
2. Engine allowlist checks (unknown condition keys, unknown text variables, duplicate ids, missing fallback tiers) via the engine's own `validate_event_templates()`.

Exit code 0 if clean, 1 if any error.

```
PYTHONPATH=. python scripts/eventkit.py validate
```

Sample output (clean):

```
validate: OK — library is clean (0 errors).
```

Sample output (errors):

```
validate: FAILED — 2 error(s):
  ERROR: template 'bad_id' (category 'competition'): unknown condition key 'totally_fake_key'. Allowed: [...]
  ERROR: competition[1]: duplicate template id 'bad_id'.
```

---

## 2. `preview`

Selects and renders a template for a given `--category` using either an inline `--context` JSON dict or a named `--preset`. Uses a fixed RNG seed (default 42) so output is deterministic.

```
PYTHONPATH=. python scripts/eventkit.py preview --category <name> [--context '<json>' | --preset <name>] [--seed <int>]
```

**Presets available:** `comp_upset`, `evict_jury_blindside`, `finale_unanimous`, `nom_revenge`, `veto_used`

**Examples:**

```
PYTHONPATH=. python scripts/eventkit.py preview --category competition --preset comp_upset
```

```
category : competition
template : comp_specific_upset
tier     : specific
text     : Upset alert: Jordan stole the HOH competition comp at just 8.0% odds, while Tyler sat at 62.0%. Last week, Rachel left; this week, the power map flips.
```

```
PYTHONPATH=. python scripts/eventkit.py preview --category eviction --preset evict_jury_blindside
```

```
category : eviction
template : evict_specific_jury_blindside
tier     : specific
text     : Jury stage, and somebody just torched a jury vote. Dan walks out blindsided — 4 to 2 — and the look on their face says they will not forget it come finale night.
```

```
PYTHONPATH=. python scripts/eventkit.py preview --category jury_finale --preset finale_unanimous
```

```
category : jury_finale
template : finale_specific_unanimous
tier     : specific
text     : A unanimous verdict. Derrick wins the season with all 7 jury votes, leaving Cody without a single vote in their favor. The jury spoke with one voice.
```

Inline context:

```
PYTHONPATH=. python scripts/eventkit.py preview --category social --context '{"event_subtype":"argument","name_a":"Janelle","name_b":"Alison"}'
```

Any keys in your context that are not in the category allowlist print a `WARNING` line.

---

## 3. `coverage`

For each category and each tracked condition key, counts how many templates at each tier (`specific`, `standard`, `fallback`) would match. Flags **black holes**: condition-value combinations where `specific + standard == 0`, meaning only the generic fallback fires.

```
PYTHONPATH=. python scripts/eventkit.py coverage
```

Sample output (excerpt):

```
====================================================================
COVERAGE REPORT
====================================================================

[competition]
  is_upset:
    False                           specific=0  standard=0  fallback=2  *** BLACK HOLE ***
    True                            specific=1  standard=0  fallback=2
  season_phase:
    early                           specific=0  standard=0  fallback=2  *** BLACK HOLE ***
    finale                          specific=1  standard=0  fallback=2
    jury                            specific=0  standard=0  fallback=2  *** BLACK HOLE ***
    ...
```

Black holes show where the library is thin. The current library at 65 templates has many — especially `winner_archetype`, `runner_up_archetype`, `evicted_archetype`, `nominee1/2_archetype`, and most `season_phase` values outside of `finale`. Those are the priority gaps for Phase 4 authoring.

---

## 4. `lint`

Informational-only (always exits 0). Reports:

- **Duplicate ids** across all category files (should be zero).
- **Impossible conditions** — templates where the same condition key has contradictory constraints (e.g. `{"eq": "blindside", "neq": "blindside"}`).
- **Near-duplicate text** within a category — pairs with Jaccard similarity > 0.90 on character 3-grams.
- **Single-use (orphan) tags** — tags that appear on only one template across the entire library and thus do not group anything.

```
PYTHONPATH=. python scripts/eventkit.py lint
```

Sample output (current library):

```
====================================================================
LINT REPORT
====================================================================

Duplicate ids across files: 0

Impossible conditions: 0

Near-duplicate text (>0.90 Jaccard): 0

Single-use tags (orphan tags): 29
  alliance_drama, alliance_driven, archetype_driven, argument, battle_back, big_move, ...

(lint exits 0 — informational only)
```

The 29 single-use tags are expected in a small library — as more templates share tag themes, this count will fall naturally.

---

## 5. `stats`

Counts templates per category, per tier, and per tag; shows total library size and a progress bar toward the ~350-template Phase 4 target.

```
PYTHONPATH=. python scripts/eventkit.py stats
```

Sample output:

```
====================================================================
STATS REPORT
====================================================================

Templates per category:
  alliance                  6
  betrayal                  6
  competition               8
  diary_room                6
  eviction                  8
  jury_finale               6
  nomination                8
  social                    5
  twist                     6
  veto_ceremony             6

Templates per tier:
  specific                 29
  standard                 20
  fallback                 16

Templates per tag (top 20):
  fallback                         16
  competition                       8
  eviction                          8
  nomination                        8
  ...

Total templates : 65
Target          : 350
Progress        : [#########-----------------------------------------] 18.6%
```

---

## Running the tests

```
PYTHONPATH=. python -m pytest backend/tests/test_eventkit.py -v
```

All 31 tests pass against the live library.
