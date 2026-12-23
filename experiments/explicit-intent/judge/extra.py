"""Exact task bootstrap, pilot overlap, hand-reading tally and statement cost. usage: python3 -I extra.py <experiments/explicit-intent>"""

# %% loading
import collections
import glob
import itertools
import json
import math
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
goals = {g["key"]: g for g in json.loads((root / "goals/counted.json").read_text())}
verdicts = {}
for p in (root / "runs/grades").glob("*-first.json"):
    d = json.loads(p.read_text())
    for v in d["result"]["structured_output"]["versions"]:
        for run in d["key"][v["letter"].strip("# ")]:
            verdicts[p.stem[:-6], run] = v
    for run in d["not written"]:
        verdicts[p.stem[:-6], run] = {"reuse": "not written"}
runs = {p.stem: json.loads(p.read_text()) for p in (root / "runs/several").glob("*.json")}


# %% exact bootstrap over the eight tasks
def per_goal(arm):
    d = collections.defaultdict(list)
    for name, r in runs.items():
        if r["arm"] == arm:
            for g in r["goals"]:
                if not goals[g]["new"]:
                    d[g].append(verdicts[g, f"several/{name}"]["reuse"] == "right")
    return {g: sum(v) / len(v) for g, v in d.items()}


task = {g: r["task"] for r in runs.values() for g in r["goals"]}
table = {a: per_goal(a) for a in "abc"}
for one, other in (("b", "a"), ("c", "b"), ("c", "a")):
    groups = collections.defaultdict(list)
    for g in table["a"]:
        groups[task[g]].append(table[one][g] - table[other][g])
    sums = [(round(sum(v) * 3), len(v)) for v in groups.values()]
    k, dist = len(sums), collections.Counter()
    for comb in itertools.combinations_with_replacement(range(k), k):
        weight = math.factorial(k)
        for times in collections.Counter(comb).values():
            weight //= math.factorial(times)
        dist[sum(sums[i][0] for i in comb) / sum(sums[i][1] for i in comb)] += weight
    total = k**k
    print(f"{one}-{other}: P(mean<0)={sum(w for x, w in dist.items() if x < -1e-12) / total:.4f} P(mean=0)={sum(w for x, w in dist.items() if abs(x) < 1e-12) / total:.4f}")

# %% pilots against counted goals
for path in sorted(glob.glob(str(root / "goals/pilot*.json"))):
    pilot = json.load(open(path))
    keys, sources, reused = {g["key"] for g in pilot}, {str(g.get("from")) for g in pilot}, {r for g in pilot for r in g["reused"] or []}
    print(pathlib.Path(path).name, len(pilot), "key overlap", keys & set(goals), "same change", [k for k, g in goals.items() if str(g.get("from")) in sources],
          "shares a known function", [k for k, g in goals.items() if set(g["reused"] or []) & reused])

# %% hand reading and statement cost
hand = json.loads((root / "runs/hand-reading.json").read_text())
print(len(hand), collections.Counter(x["run"].split("/")[0] for x in hand), collections.Counter(x["run"].split("-")[-2] for x in hand), [x["my reading"] for x in hand if x["my reading"] != "accepted"])
for project in ("pypdf", "basstler"):
    total = 0.0
    for p in (root / "statements" / f"raw-{project}").rglob("*.json"):
        d = json.loads(p.read_text())
        for item in d if isinstance(d, list) else [d]:
            item = item.get("outcome", item)
            total += (item.get("result") or {}).get("total_cost_usd", 0)
    print(project, "statement dollars", round(total, 2))
for pattern in ("goals/drafts*.json", "goals/missed/**/*.json"):
    def walk(x):
        if isinstance(x, dict):
            return x["total_cost_usd"] if "total_cost_usd" in x else sum(map(walk, x.values()))
        return sum(map(walk, x)) if isinstance(x, list) else 0
    print(pattern, round(sum(walk(json.load(open(p))) for p in glob.glob(str(root / pattern), recursive=True)), 2))
