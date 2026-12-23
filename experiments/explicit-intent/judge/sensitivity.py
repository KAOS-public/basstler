"""Power of the design, and the comparison without the goals found to be faulty.

usage: python3 -I sensitivity.py <experiment>
"""

# %% loading
import collections
import json
import pathlib
import random
import re
import statistics
import sys

root = pathlib.Path(sys.argv[1])
exec((pathlib.Path(__file__).parent / "recompute.py").read_text().split("# %% main table")[0].replace("sys.argv[1]", "str(root)"))
task = {g: r["task"] for r in runs["several"].values() for g in r["goals"]}


def table(arm, folder="several", measure="reuse", keep=lambda g: True):
    values = collections.defaultdict(list)
    for name, run in sorted(runs[folder].items()):
        if run["arm"] == arm:
            for g in run["goals"]:
                if not goals[g]["new"] and keep(g):
                    v = verdicts[g, f"{folder}/{name}"]
                    values[g].append(float(v["reuse"] == "right" if measure == "reuse" else v["correct"]))
    return values


def interval(differences, clusters, seed=1, draws=10000):
    groups = collections.defaultdict(list)
    for g, d in differences.items():
        groups[clusters[g]].append(d)
    groups, rng = list(groups.values()), random.Random(seed)
    means = sorted(statistics.mean([d for c in rng.choices(groups, k=len(groups)) for d in c]) for _ in range(draws))
    return means[int(draws * 0.025)], means[int(draws * 0.975) - 1]


def compare(folder, measure, keep, label):
    tables = {a: {g: statistics.mean(v) for g, v in table(a, folder, measure, keep).items()} for a in "abc"}
    cells = [f"{label:34s} {folder:7s} {measure:7s} n={len(tables['a'])} " + " ".join(f"{a.upper()} {100 * statistics.mean(t.values()):.1f}" for a, t in tables.items())]
    for one, other in (("b", "a"), ("c", "b"), ("c", "a")):
        d = {g: tables[one][g] - tables[other][g] for g in tables[one]}
        low, high = interval(d, task if folder == "several" else {g: g for g in d})
        cells.append(f"{one}-{other} {100 * statistics.mean(d.values()):+.1f} [{100 * low:.1f}, {100 * high:.1f}]")
    print(" | ".join(cells))


# %% without faulty goals
EXISTING_WHOLE = {"pypdf-w0", "pypdf-w13", "pypdf-w25"}
PILOT_CHANGES = {"basstler-w7", "basstler-w37", "pypdf-w0", "pypdf-w25"}
for label, keep in (("as published", lambda g: True), ("without whole-function goals", lambda g: g not in EXISTING_WHOLE),
                    ("without pilot-change goals", lambda g: g not in PILOT_CHANGES), ("without both", lambda g: g not in EXISTING_WHOLE | PILOT_CHANGES)):
    for folder in ("several", "single"):
        for measure in ("reuse", "correct"):
            compare(folder, measure, keep, label)

# %% interval drawn over goals instead of tasks
tables = {a: {g: statistics.mean(v) for g, v in table(a).items()} for a in "abc"}
for one, other in (("b", "a"), ("c", "b"), ("c", "a")):
    d = {g: tables[one][g] - tables[other][g] for g in tables[one]}
    print(f"goals drawn, {one}-{other}: [%.1f, %.1f]" % tuple(100 * x for x in interval(d, {g: g for g in d})))

# %% spread between repetitions of one arm
for arm in "abc":
    values = table(arm)
    print("right reuse by repetition", arm.upper(), [round(100 * statistics.mean(v[i] for v in values.values()), 1) for i in range(3)])

# %% power
baseline = {g: statistics.mean(v) for g, v in table("a").items()}
# Shrink towards the mean so that goals A always passed can still fail in a new run.
smoothed = {g: (3 * p + 0.77) / 4 for g, p in baseline.items()}


def power(removed_share, chances, trials=1500):
    """Share of simulated experiments whose lower bound is above zero when the treatment removes this share of A's failures."""
    rng, hits, gains = random.Random(7), 0, []
    for trial in range(trials):
        d = {}
        for g, p in chances.items():
            q = p + removed_share * (1 - p)
            d[g] = (sum(rng.random() < q for _ in range(3)) - sum(rng.random() < p for _ in range(3))) / 3
        hits += interval(d, task, seed=trial, draws=400)[0] > 1e-9
    return hits / trials, 100 * removed_share * statistics.mean(1 - p for p in chances.values())


for label, chances in (("goal chances as A showed them", baseline), ("smoothed", smoothed)):
    for share in (0.0, 0.2, 0.35, 0.5, 0.65, 0.8):
        hit, gain = power(share, chances)
        print(f"power [{label}] failures removed {share:.0%} = gain {gain:.1f} points: {hit:.2f}")
