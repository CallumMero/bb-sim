# BAL-04 | More seasons without alliances after the generation redesign

- Parent checklist items BAL-04, BAL-08 and BAL-09
- Status: ready-for-human
- Priority P1. Fewer seasons show alliance strategy and betrayal.
- Owner: BB-Sim game design
- Discovered 27 December 2026 on Windows, Python 3.12.10. Engine only.

## Reproduction

Compare `b84bf08` and `237e93d` with the pinned development dependencies. In each checkout run the following Python from the repository root. Each season starts in a new temporary universe. Use Classic defaults, 14 rookies, no interventions, seeds 0 through 99. The seeds match across builds, but cast generation and simulation draws can differ. This comparison cannot isolate one causal mechanism.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from backend.tests.season_helpers import create_season, play_out, rows
import csv, sys
with TemporaryDirectory() as tmp:
 writer=csv.writer(sys.stdout)
 writer.writerow(["seed","formed","dissolved","exposed","betrayal"])
 for seed in range(100):
  db=Path(tmp)/f'{seed}.db'
  create_season({'houseguest_count':14,'seed':seed},db_path=db)
  play_out(db)
  events=dict(rows(db,"SELECT event_type, COUNT(*) FROM events GROUP BY event_type"))
  writer.writerow([seed]+[events.get(k,0) for k in ("alliance_formed","alliance_dissolved","alliance_exposed","betrayal")])
```

Expected behaviour is a plausible mix of groups across seasons. No target frequency has been approved. The [per-seed counts](../baselines/alliance-counts-237e93d.csv) show 464 formations on the redesign versus 876 on the historical build. Seasons with no formation rose from 5 to 27. The average difference was −4.12 formations per season (approximate paired 95% interval −5.46 to −2.78). Seed 2 produced no alliance on the redesign and nine formations previously.

## Acceptance and regression

Review quiet seasons, compare formation eligibility and actual draws with controlled casts and agree a frequency range before tuning. Include sizes, survival, membership limits, returning casts and fresh seeds. Keep this distinct from event timing and label-invariance checks. No alliance parameters changed.
