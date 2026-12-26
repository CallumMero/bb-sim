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
text     : The smart money was nowhere near Jordan. Milo had far better odds, and a week after Bea walked out the door, the house has a brand new surprise to pretend it saw coming.
```

```
PYTHONPATH=. python scripts/eventkit.py preview --category eviction --preset evict_jury_blindside
```

```
category : eviction
template : evict_specific_jury_blindside
tier     : specific
text     : Remy never saw it coming, 4 to 2, and now they get to sit on the jury and think about it.
```

```
PYTHONPATH=. python scripts/eventkit.py preview --category jury_finale --preset finale_unanimous
```

```
category : jury_finale
template : finale_specific_unanimous
tier     : specific
text     : Every single jury vote, all 7 of them, goes to Mateo. Jules made it to the final two and got the best view of somebody else's landslide.
```

Inline context:

```
PYTHONPATH=. python scripts/eventkit.py preview --category social --context '{"event_subtype":"argument","name_a":"Noor","name_b":"Tess"}'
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

Black holes show where the library is thin.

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

Orphan tags are expected in a small library. As more templates share tag themes, the count falls.

---

## 5. `stats`

Counts templates per category, per tier, and per tag, then shows progress toward the release target of 330. Release content leaves out twists and any template marked `"unreachable": true`.

```
PYTHONPATH=. python scripts/eventkit.py stats
```

---

## 6. `simulate`

Plays seeded Classic seasons in a temporary database and reports what was really narrated: fallback share, templates never seen, and the worst repetition. Use it after every content change; `coverage` only checks conditions one at a time.

```
PYTHONPATH=. python scripts/eventkit.py simulate --seasons 12 --seed 100
```

---

## 7. Writing a template

- Say only what the conditions prove. The facts come from `backend/app/engine/narrative_facts.py`; the allowed keys are listed in `event_engine.py`. Competition entries record odds, not how anyone played, so never write a photo finish.
- A template is skipped when a condition fails or when a name it uses is unknown.
- `{hoh_name}` is the full name and `{hoh_first}` the spoken one. Confessionals use first names.
- Leave `state_changes` empty and `tag_cooldown_weeks` at 0 unless related lines really must block each other. A category's own tag never blocks.
- `nominates_*` and `is_payback` are false for the automatic final-three block, because nobody chose it.
- Mark a line `"unreachable": true` if it needs a fact the simulation never records.
- Add a matching case and a near miss to `backend/tests/test_narrative_templates.py`. A missing case fails the suite.

---

## Running the tests

```
PYTHONPATH=. python -m pytest backend/tests/test_eventkit.py -v
```
