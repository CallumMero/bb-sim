"""BAL-08 generation study. Run from the repository root with python -m scripts.profile_study."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random
import subprocess
import sys

import numpy as np

from backend.app.engine.correlation_matrix import CORRELATION_RULES
from backend.app.generation.archetypes import classify
from backend.app.generation.demographics import generate_age
from backend.app.generation.generator import draw_base, resolve_scores
from backend.app.models.attributes import AttributeName as A

NAMES = [a.value.replace("_", " ").title() for a in A]

# Import the old engine in a separate process, without touching a player database.
HISTORICAL = """
from random import Random
import sys
from backend.app.generation.generator import generate_attributes
from backend.app.generation.archetypes import get_random_archetype
from backend.app.generation.demographics import generate_age
from backend.app.models.attributes import AttributeName
seed, n = map(int, sys.argv[1:])
ages, rng = Random(seed), Random(seed+3)
result = bytearray()
for _ in range(n):
    profile = generate_attributes(get_random_archetype(rng), 1, rng, age=generate_age(ages))
    result.extend(profile.get(name).base_value for name in AttributeName)
sys.stdout.buffer.write(result)
"""


def git(path, *args):
    return subprocess.check_output(["git", *args], cwd=path, text=True).strip()


def sample(n, seed):
    ages, bases, rules, alternative = (Random(seed + i) for i in (0, 1, 2, 2))
    age = np.empty(n, dtype=int)
    base, raw, former = (np.empty((n, len(A))) for _ in range(3))
    effects, applied = (np.empty((n, 20)) for _ in range(2))
    labels = Counter()
    for i in range(n):
        age[i] = generate_age(ages)
        scores = draw_base(bases)
        profile = resolve_scores(scores, rules, age=int(age[i]))
        strong = resolve_scores(scores, alternative, age=int(age[i]), former_physical=True)
        labels[classify(profile.final)[0]] += 1
        base[i] = [scores[a] for a in A]
        raw[i] = [profile.raw[a] for a in A]
        former[i] = [strong.raw[a] for a in A]
        effects[i] = [profile.effects[k] for k in range(1, 21)]
        applied[i] = [profile.applied[k] for k in range(1, 21)]
        if not np.array_equal(np.rint(raw[i]).clip(1, 100), [profile.final[a] for a in A]):
            raise ValueError(f"Profile {i} does not match the production rounding rule")
    if rules.getstate() != alternative.getstate():
        raise ValueError("Physical comparisons lost random draw alignment")
    return age, base, raw, former, effects, applied, labels


def final(raw):
    return np.rint(raw).clip(1, 100)


def endpoints(scores):
    return (scores == 1) | (scores == 100)


def tails(scores):
    return (scores <= 5) | (scores >= 95)


def rate(mask):
    return round(float(mask.mean() * 100), 5)


def paired(delta):
    """Mean and normal 95% interval. Each independent observation is one profile."""
    mean = delta.mean()
    margin = 1.96 * delta.std(ddof=1) / np.sqrt(len(delta))
    return [round(float(x), 5) for x in (mean, mean - margin, mean + margin)]


def describe(scores, raw=None):
    stats = dict(
        mean=float(scores.mean()),
        sd=float(scores.std()),
        percentiles=np.percentile(scores, [1, 5, 25, 50, 75, 95, 99]).tolist(),
        one=rate(scores == 1),
        hundred=rate(scores == 100),
        low=rate(scores <= 5),
        high=rate(scores >= 95),
        distribution=np.bincount(scores.astype(int), minlength=101)[1:].tolist(),
    )
    if raw is not None:
        rounded = np.rint(raw)
        stats.update(
            raw_below=rate(raw < 1),
            raw_above=rate(raw > 100),
            clipped_low=rate(rounded < 1),
            clipped_high=rate(rounded > 100),
            rounded_to_one=rate(rounded == 1),
            rounded_to_hundred=rate(rounded == 100),
        )
    return stats


def compare(before, after, mask):
    a, b = mask(before), mask(after)
    return dict(new=int((b & ~a).sum()), returned=int((a & ~b).sum()), delta_pp=paired(100.0 * b - 100.0 * a))


def physical_bands(age, intelligence, effects, moderate, stronger):
    bands = []
    for group, ages in [("21–27", age < 28), ("28–45", age >= 28)]:
        for lo, hi in [(-np.inf, 30), (30, 50), (50, 70), (70, np.inf)]:
            selected = ages & (intelligence >= lo) & (intelligence < hi)
            d = effects[selected, 16:]
            if len(d) < 2:
                continue
            m = endpoints(moderate[selected, :4]).mean(axis=1)
            s = endpoints(stronger[selected, :4]).mean(axis=1)
            bands.append(
                dict(
                    age=group,
                    intelligence=f"[{lo}, {hi})",
                    n=len(d),
                    zero=rate(d == 0),
                    any_reduction=rate((d < 0).any(axis=1)),
                    all_reduced=rate((d < 0).all(axis=1)),
                    any_boost=rate((d > 0).any(axis=1)),
                    all_boosted=rate((d > 0).all(axis=1)),
                    moderate=rate(m),
                    stronger=rate(s),
                    delta_pp=paired(100 * (m - s)),
                )
            )
    return bands


def study(n, seed, historical):
    previous = np.frombuffer(
        subprocess.check_output([sys.executable, "-c", HISTORICAL, str(seed), str(n)], cwd=historical), dtype=np.uint8
    ).reshape(n, len(A))
    age, base, raw, former, effects, applied, labels = sample(n, seed)
    before, after, stronger = map(final, (base, raw, former))
    attributes = {}
    for i, name in enumerate(NAMES):
        a, b = before[:, i], after[:, i]
        attributes[name] = dict(
            independent=describe(a, base[:, i]),
            approved=describe(b, raw[:, i]),
            former=describe(stronger[:, i], former[:, i]),
            historical=describe(previous[:, i]),
            mean_change=paired(b - a),
            endpoints=compare(a, b, endpoints),
            tails=compare(a, b, tails),
            raw_outside=compare(base[:, i], raw[:, i], lambda x: (x < 1) | (x > 100)),
        )
    rules = []
    for j, rule in enumerate(CORRELATION_RULES):
        i = list(A).index(rule.target)
        # Remove only this applied contribution, leaving upstream effects and ranks fixed.
        without = final(raw[:, i] - applied[:, j])
        added = tails(after[:, i]) & ~tails(before[:, i])
        rules.append(
            dict(
                number=j + 1,
                source=rule.source.value,
                target=rule.target.value,
                nonzero=int(np.count_nonzero(effects[:, j])),
                new_tail_crossings=int((added & ~tails(without)).sum()),
            )
        )

    def summary(scores):
        return dict(
            endpoints=rate(endpoints(scores)), physical=rate(endpoints(scores[:, :4])), tails=rate(tails(scores))
        )

    return dict(
        n=n,
        seed=seed,
        revision=git(".", "rev-parse", "HEAD"),
        historical_revision=git(historical, "rev-parse", "HEAD"),
        python=sys.version.split()[0],
        numpy=np.__version__,
        streams="age=seed, base=seed+1, matched rules=seed+2, historical=seed+3",
        summary={
            name: summary(scores)
            for name, scores in zip(
                ["independent", "approved", "former", "historical"], [before, after, stronger, previous]
            )
        },
        endpoint_change_pp=paired(100 * (endpoints(after).mean(1) - endpoints(before).mean(1))),
        physical_change_pp=paired(100 * (endpoints(after[:, :4]).mean(1) - endpoints(stronger[:, :4]).mean(1))),
        physical_bands=physical_bands(age, base[:, list(A).index(A.INTELLIGENCE)], effects, after, stronger),
        primary_labels=labels,
        attributes=attributes,
        rules=rules,
        correlations=np.corrcoef(after.T).round(5).tolist(),
    )


def interval(values):
    mean, low, high = values
    return f"{mean:+.3f} [{low:+.3f}, {high:+.3f}]"


def chart(name, data):
    """Overlay integer-frequency distributions using the same axes within a panel."""
    limit = max(max(row["distribution"]) for row in data.values())
    paths = []
    for key, color in [("historical", "#ab789b"), ("independent", "#d78b27"), ("approved", "#067673")]:
        dist = data[key]["distribution"]
        points = " ".join(f"{10 + i * 3},{103 - 95 * y / limit:.2f}" for i, y in enumerate(dist))
        paths.append(f'<polyline points="{points}" stroke="{color}" stroke-width="1.8" fill="none"/>')
    return f"""<article><b>{name}</b><svg viewBox="0 0 320 124" role="img" aria-label="{name} score frequencies">
    <path d="M10 8V103H307M157 8V103" stroke="#c7d8dc" fill="none"/>
    {"".join(paths)}<text x="10" y="119">1</text><text x="150" y="119">50</text><text x="286" y="119">100</text>
    </svg></article>"""


def heatmap(data):
    cells = []
    for name, values in zip(NAMES, data["correlations"]):
        row = f"<tr><th>{name}</th>"
        for other, r in zip(NAMES, values):
            color = "10,115,110" if r >= 0 else "180,78,24"
            ink = "white" if abs(r) > 0.56 else "#102935"
            row += (
                f'<td style="background:rgba({color},{abs(r):.3f});color:{ink}" '
                f'title="{name} × {other} = {r:.4f}">{r:.2f}</td>'
            )
        cells.append(row + "</tr>")
    header = "".join(f"<th>{name}</th>" for name in NAMES)
    return f'<div><table class="heat"><tr><th></th>{header}</tr>{"".join(cells)}</table></div>'


def table(headers, rows):
    labels = "".join(f"<th>{s}</th>" for s in headers.split("|"))
    body = "".join("<tr>" + "".join(f"<td>{x}</td>" for x in row) + "</tr>" for row in rows)
    return f"<div><table><thead><tr>{labels}</tr></thead><tbody>{body}</tbody></table></div>"


def render(data):
    attr = data["attributes"]

    def fmt(x):
        return f"{x:.3f}"

    summary = table(
        "Generator|At 1 or 100 (%)|Physical at 1 or 100 (%)|At ≤5 or ≥95 (%)",
        ([name.title(), *(fmt(x) for x in row.values())] for name, row in data["summary"].items()),
    )
    shifts = table(
        "Attribute|Mean change|New endpoints|Back inside|Endpoint change (pp)|New tails|Back inside|Tail change (pp)",
        (
            [
                name,
                interval(d["mean_change"]),
                *[
                    item
                    for key in ("endpoints", "tails")
                    for item in (d[key]["new"], d[key]["returned"], interval(d[key]["delta_pp"]))
                ],
            ]
            for name, d in attr.items()
        ),
    )
    bands = table(
        "Age|Starting intelligence|Profiles|Zero effects|Any drop|Four drops|Any boost|Four boosts|Moderate|Stronger|Change (pp)",
        (
            [
                d["age"],
                d["intelligence"],
                d["n"],
                *[
                    fmt(d[k])
                    for k in (
                        "zero",
                        "any_reduction",
                        "all_reduced",
                        "any_boost",
                        "all_boosted",
                        "moderate",
                        "stronger",
                    )
                ],
                interval(d["delta_pp"]),
            ]
            for d in data["physical_bands"]
        ),
    )
    detail = ""
    for key in ("approved", "independent", "former", "historical"):
        header = "Attribute|Mean|SD|P1 / 5 / 25 / 50 / 75 / 95 / 99|1|100|≤5|≥95"
        fields = ["one", "hundred", "low", "high"]
        if key != "historical":
            header += "|Raw <1|Raw >100|Clip low|Clip high|Round to 1|Round to 100"
            fields.extend(
                ["raw_below", "raw_above", "clipped_low", "clipped_high", "rounded_to_one", "rounded_to_hundred"]
            )
        detail += (
            f"<details><summary>{key.title()}</summary>"
            + table(
                header,
                (
                    [
                        name,
                        fmt(row["mean"]),
                        fmt(row["sd"]),
                        " / ".join(f"{x:g}" for x in row["percentiles"]),
                        *(fmt(row[k]) for k in fields),
                    ]
                    for name, d in attr.items()
                    for row in [d[key]]
                ),
            )
            + "</details>"
        )
    rules = table(
        "Rule|Source|Target|Nonzero effects|New tail crossings",
        (row.values() for row in sorted(data["rules"], key=lambda r: -r["new_tail_crossings"])),
    )
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
    <title>BB-Sim • Attribute generation study</title><style>
    body{{font:16px/1.5 system-ui;background:#f4f7f7;color:#16313f;margin:auto;max-width:1380px;padding:4%}}
    h1{{font-size:clamp(30px,4vw,56px);letter-spacing:-.04em;margin:0}}h2{{margin-top:2em}}
    p{{max-width:85ch}}small,summary{{color:#086763;font-weight:700}}summary{{cursor:pointer;padding:10px}}
    div{{overflow:auto}}table{{background:white;border-collapse:collapse;font-size:13px;font-variant-numeric:tabular-nums;width:100%}}
    td,th{{padding:7px;text-align:right;white-space:nowrap;border-bottom:1px solid #dde7ea}}
    th{{background:#e4edef}}td:first-child,th:first-child{{text-align:left}}
    .heat td{{padding:3px}}.heat tr:first-child th{{writing-mode:vertical-rl;vertical-align:bottom}}
    section{{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px}}
    article{{background:white;padding:14px}}svg{{width:100%;font-size:11px;fill:#395863}}
    </style><small>BB-SIM &nbsp; / &nbsp; BAL-08 &nbsp; / &nbsp; {data["revision"][:10]}</small>
    <h1>How correlations shape the cast</h1>
    <p>{data["n"]:,} matched profiles · seed {data["seed"]} · Python {data["python"]} · NumPy {data["numpy"]}</p>
    <p>Correlations changed the share of scores at either endpoint by <b>{interval(data["endpoint_change_pp"])} percentage points</b>.
    Brackets show approximate 95% intervals using paired differences across profiles. These observations do not set balance targets.</p>
    {summary}<p>Independent and approved use the same initial scores and age. Former uses the same draws with stronger physical coefficients.
    Historical is the separate, range-constrained generator at {data["historical_revision"][:10]}.</p>
    <h2>Distributions by score</h2><p><b style="color:#067673">Approved</b> · <b style="color:#995508">Independent</b> ·
    <b style="color:#875078">Historical</b>. Each panel shows counts from zero to its own peak.</p>
    <section>{"".join(chart(name, {k: d[k] for k in ("approved", "independent", "historical")}) for name, d in attr.items())}</section>
    <h2>Where scores crossed a boundary</h2><p>Endpoints are 1 and 100. Tails include scores ≤5 or ≥95.
    Counts compare approved against independent. Changes in rates use percentage points (pp).</p>{shifts}
    <h2>Score statistics</h2><p>All rates are percentages. Clipping counts rounded values outside 1–100.
    Rounding counts values that landed exactly on a boundary before clipping. Historical data retain only final scores.</p>{detail}
    <h2>Physical effects</h2><p>Moderate minus stronger physical endpoint rate, in percentage points
    <b>{interval(data["physical_change_pp"])}</b>. Zero is the share of direct effects. Drops and boosts count profiles
    with one or more, or all four, direct effects in that direction. Moderate and stronger show final physical endpoint rates. All rates in %.</p>{bands}
    <h2>Which rules contributed to new tails?</h2><p>Counts show how often removing a single weighted contribution
    would return a new tail score to the interior. Ranks and downstream effects stay fixed. Multiple rules can contribute to one crossing.</p>{rules}
    <h2>Final score correlations</h2><p>Pearson correlations range from −1 (orange) to +1 (teal). Hover for precision.</p>
    {heatmap(data)}</html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--historical", required=True, type=Path, help="Clean worktree at b84bf08")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--profiles", type=int, default=100_000)
    parser.add_argument("--seed", type=int, default=270126)
    args = parser.parse_args()
    if args.profiles < 2:
        parser.error("Provide at least two profiles")
    if git(args.historical, "rev-parse", "HEAD") != "b84bf08cef7a0f143666bafc648df146f692e393" or git(
        args.historical, "status", "--porcelain"
    ):
        parser.error("Use a clean checkout of b84bf08 for the historical comparison")
    if git(".", "status", "--porcelain", "--", "backend/app", "scripts/profile_study.py"):
        parser.error("Commit generator and diagnostic changes before measuring")
    args.output.mkdir(parents=True, exist_ok=False)
    data = study(args.profiles, args.seed, args.historical)
    (args.output / "profiles.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    (args.output / "profiles.html").write_text(render(data), encoding="utf-8")
    print(data["summary"])


if __name__ == "__main__":
    main()
