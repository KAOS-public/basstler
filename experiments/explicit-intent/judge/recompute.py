"""Independent recomputation of the README's numbers from the raw runs, grades and staleness files.

usage: python3 -I recompute.py <experiments/explicit-intent>
"""

# %% loading
import collections
import itertools
import json
import pathlib
import random
import statistics
import sys

root = pathlib.Path(sys.argv[1])
load = lambda p: json.loads((root / p).read_text())
goals = {g["key"]: g for g in load("goals/counted.json")}
ORDER = ("not written",)
verdicts, problems = {}, []
for path in sorted((root / "runs/grades").glob("*-first.json")):
    goal, data = path.stem[: -len("-first")], load(path.relative_to(root))
    for version in data["result"]["structured_output"]["versions"]:
        letter = version["letter"].strip("# ")
        if letter not in data["key"]:
            problems.append(("unknown letter", goal, version["letter"]))
        for run in data["key"].get(letter, []):
            if (goal, run) in verdicts:
                problems.append(("double", goal, run))
            verdicts[goal, run] = version
    for run in data["not written"]:
        verdicts[goal, run] = {"reuse": "not written", "wrong_reuse": [], "duplicated": [], "correct": False}
    if data["missing"]:
        problems.append(("missing", goal, data["missing"]))
runs = {f: {p.stem: json.loads(p.read_text()) for p in sorted((root / "runs" / f).glob("*.json"))} for f in ("several", "single")}

# %% main table
MEASURES = {
    "right": lambda v: v["reuse"] == "right",
    "right or part": lambda v: v["reuse"] in ("right", "part"),
    "wrong": lambda v: bool(v["wrong_reuse"]),
    "repeats": lambda v: bool(v["duplicated"]),
    "repeated lines": lambda v: sum(d["lines"] for d in v["duplicated"]),
    "correct": lambda v: v["correct"],
}


def per_goal(folder, arm, measure, keep):
    values = collections.defaultdict(list)
    for name, run in runs[folder].items():
        if run["arm"] == arm:
            for goal in run["goals"]:
                if keep(goal):
                    values[goal].append(float(MEASURES[measure](verdicts[goal, f"{folder}/{name}"])))
    return {g: statistics.mean(v) for g, v in values.items()}


def task_of(folder):
    return {g: r["task"] for r in runs[folder].values() for g in r["goals"]}


def bootstrap(differences, clusters, seed, draws=10000):
    groups = collections.defaultdict(list)
    for goal, d in differences.items():
        groups[clusters[goal]].append(d)
    groups = list(groups.values())
    rng, means = random.Random(seed), []
    for _ in range(draws):
        drawn = [d for g in rng.choices(groups, k=len(groups)) for d in g]
        means.append(statistics.mean(drawn))
    means.sort()
    return round(100 * means[int(draws * 0.025)], 1), round(100 * means[int(draws * 0.975) - 1], 1)


reuse_goal = lambda g: not goals[g]["new"]
for folder in runs:
    print(f"== {folder}: tasks {len(set(task_of(folder).values()))}, runs {len(runs[folder])}, reuse goals {sum(map(reuse_goal, task_of(folder)))}, other {sum(not reuse_goal(g) for g in task_of(folder))}")
    for measure in MEASURES:
        table = {a: per_goal(folder, a, measure, reuse_goal) for a in "abc"}
        scale = 1 if measure == "repeated lines" else 100
        print(f"  {measure:15s}", {a.upper(): round(scale * statistics.mean(t.values()), 1) for a, t in table.items()})
    for measure in ("right", "correct"):
        table = {a: per_goal(folder, a, measure, reuse_goal) for a in "abc"}
        for one, other in (("b", "a"), ("c", "b"), ("c", "a")):
            d = {g: table[one][g] - table[other][g] for g in table[one]}
            print(f"  {measure} {one}-{other}: {100 * statistics.mean(d.values()):+.1f} interval(seed 1) {bootstrap(d, task_of(folder), 1)} "
                  f"goals up {sum(v > 0 for v in d.values())} down {sum(v < 0 for v in d.values())}")
    for arm in "abc":
        own = [r for r in runs[folder].values() if r["arm"] == arm]
        usage = [r["result"]["usage"] for r in own]
        print(f"  cost {arm.upper()}: runs {len(own)} seconds {statistics.mean(r['seconds'] for r in own):.1f} dollars {statistics.mean(r['result']['total_cost_usd'] for r in own):.3f} "
              f"read {statistics.mean(u['input_tokens'] + u['cache_creation_input_tokens'] + u['cache_read_input_tokens'] for u in usage):.0f} written {statistics.mean(u['output_tokens'] for u in usage):.0f} "
              f"used help {sum(bool(r['asked']) if arm == 'c' else any('STATEMENTS' in json.dumps(s['input']) for s in r['steps']) for r in own)}")
    total = sum(r["result"]["total_cost_usd"] for r in runs[folder].values())
    print("  total dollars", round(total, 2))
    bad = [n for n, r in runs[folder].items() if not r["result"] or r["result"]["is_error"] or r["result"]["subtype"] != "success" or not r["code"]]
    print("  unfinished", bad)

# %% subsets
print("== subsets (right reuse, per arm, share of goal means; and count of right versions)")
missed = [g for g in goals if goals[g]["kind"] == "missed"]
for folder in runs:
    for label, keep in (("missed all", lambda g: goals[g]["kind"] == "missed"),
                        ("missed basstler", lambda g: goals[g]["kind"] == "missed" and goals[g]["project"] == "basstler"),
                        ("whole", lambda g: goals[g]["kind"] == "whole"),
                        ("basstler", lambda g: reuse_goal(g) and goals[g]["project"] == "basstler"),
                        ("pypdf", lambda g: reuse_goal(g) and goals[g]["project"] == "pypdf")):
        out = {}
        for arm in "abc":
            t = per_goal(folder, arm, "right", keep)
            reps = 3 if folder == "several" else 1
            out[arm.upper()] = f"{sum(t.values()) * reps:.0f}/{len(t) * reps}"
        print(" ", folder, label, out)
    for g in missed:
        print("   ", folder, g, {a: [verdicts[g, f"{folder}/{n}"]["reuse"] for n, r in runs[folder].items() if r["arm"] == a and g in r["goals"]] for a in "abc"})

# %% goals nothing achieves
print("== goals nothing achieves: versions with wrong reuse or repeated code")
for folder in runs:
    for name, run in runs[folder].items():
        for g in run["goals"]:
            v = verdicts[g, f"{folder}/{name}"]
            if goals[g]["new"] and (v["wrong_reuse"] or v["duplicated"] or v["reuse"] != "nothing to reuse"):
                print(" ", folder, name, g, v["reuse"], v["wrong_reuse"], v["duplicated"])

# %% where the main measure differs between arms
print("== goals whose right-reuse share differs between arms (several)")
table = {a: per_goal("several", a, "right", reuse_goal) for a in "abc"}
for g in table["a"]:
    if len({table[a][g] for a in "abc"}) > 1:
        print(" ", g, goals[g]["kind"], {a: round(table[a][g] * 3) for a in "abc"}, task_of("several")[g])
print("goals all three arms right in all reps:", sum(all(table[a][g] == 1 for a in "abc") for g in table["a"]),
      "| all arms never right:", sum(all(table[a][g] == 0 for a in "abc") for g in table["a"]))

# %% exact sign-flip test over tasks
for one, other in (("b", "a"), ("c", "b"), ("c", "a")):
    sums = collections.defaultdict(float)
    for g in table[one]:
        sums[task_of("several")[g]] += table[one][g] - table[other][g]
    sums, seen = list(sums.values()), abs(sum(sums.values()))
    hits = sum(abs(sum(s * x for s, x in zip(signs, sums))) >= seen - 1e-9 for signs in itertools.product((1, -1), repeat=len(sums)))
    print(f"sign-flip p over tasks {one}-{other}: {hits}/{2 ** len(sums)} = {hits / 2 ** len(sums):.3f}; task sums {[round(x, 2) for x in sums]}")

# %% program alone
rows = load("runs/program-alone.json")
for variant in ("checked", "checks ignored", "purpose alone"):
    ranks = [r[variant]["rank"] for r in rows if r["known"]]
    known_of = {r["goal"]: r for r in rows}
    print("D", variant, "first", sum(x == 1 for x in ranks), "five", sum(bool(x) and x <= 5 for x in ranks), "of", len(ranks),
          "first answer only known", sum(set(r[variant]["answers"][0]["calls"]) <= set(r["known"]) for r in rows if r["known"] and r[variant]["answers"]),
          "mean s", round(statistics.mean(r[variant]["seconds"] for r in rows), 2))
print("D first answers changed by ignoring checks:", sum(r["checked"]["answers"][:1] != r["checks ignored"]["answers"][:1] and r["checked"]["answers"][0]["calls"] != r["checks ignored"]["answers"][0]["calls"] for r in rows))
multi = [r for r in rows if len(r["known"]) >= 2]
print("D goals with 2+ known", len(multi), "with a pair of known in top five",
      sum(any(len(a["calls"]) == 2 and set(a["calls"]) <= set(r["known"]) for a in r["checked"]["answers"]) for r in multi))
for label, keep in (("reuse", True), ("new", False)):
    scores = [r["checked"]["answers"][0]["score"] for r in rows if bool(r["known"]) == keep]
    print("D best score", label, min(scores), max(scores))

# %% statements
for project in ("pypdf", "basstler"):
    st = load(f"statements/{project}.json")
    print(project, "functions", len(st), "statement status", collections.Counter(s.get("status") for s in st),
          "outcomes", collections.Counter(o.get("status") for s in st for o in s["outcomes"]),
          "needs", collections.Counter(o.get("status") for s in st for o in s["needs"]))

# %% staleness
rows = [r for p in ("pypdf", "basstler") for r in load(f"runs/staleness-{p}.json")]
c = collections.Counter()
for r in rows:
    check, tests = bool(r["false: check noticed"]), bool(r["false: tests noticed"])
    c.update(check=check, tests=tests, check_alone=check and not tests, tests_alone=tests and not check, neither=not check and not tests,
             judged=r["status before"] == "checked", judged_noticed=check and r["status before"] == "checked",
             harmless=bool(r["harmless: check noticed"]), harmless_tests=bool(r["harmless: tests noticed"]))
print("staleness", len(rows), dict(c))

# %% agreement of passes and dollar totals
same = collections.Counter()
for path in sorted((root / "runs/grades").glob("*-second.json")):
    goal = path.stem[: -len("-second")]
    def table_of(which):
        d = load(f"runs/grades/{goal}-{which}.json")
        return {run: v for v in d["result"]["structured_output"]["versions"] for run in d["key"][v["letter"].strip("# ")]}
    one, two = table_of("first"), table_of("second")
    for run in one:
        same.update(versions=1, reuse=one[run]["reuse"] == two[run]["reuse"], correct=one[run]["correct"] == two[run]["correct"])
print("two passes", dict(same))
print("grading dollars", round(sum(json.loads(p.read_text())["result"]["total_cost_usd"] for p in (root / "runs/grades").glob("*.json")), 2))
dollars = lambda paths: round(sum((json.loads(p.read_text()).get("result") or {}).get("total_cost_usd", 0) or 0 for p in paths if isinstance(json.loads(p.read_text()), dict)), 2)
for label, pattern in (("pilots", "pilots/**/*.json"), ("step2", "step2/judgements*/*.json"), ("step2 ref", "step2/refutations*/*.json"), ("statements raw", "statements/raw*/**/*.json")):
    print(label, dollars(root.glob(pattern)))
print("letters/verdict problems", problems, "verdicts", len(verdicts))
