"""Draft goals from functions real changes added after the snapshot.

usage: draft_goals.py PROJECT MINED.json CATALOGUE.json SNAPSHOT_FOLDER OUT.json WANTED WANTED_NEW PARALLEL [PROMPT]
"""

import collections
import concurrent.futures
import json
import os
import pathlib
import random
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from headless_agent import run

project, mined, catalogue, snapshot, out, wanted, wanted_new, parallel, *kind = sys.argv[1:]
kind = kind[0] if kind else "draft-goal.md"
prompts = pathlib.Path(__file__).parent.parent / "prompts"
BUILTIN = {n for t in (str, bytes, dict, list, set, int, float, tuple) for n in dir(t)} | {
    "write", "read", "seek", "tell", "close", "run", "wait", "main", "name", "group", "logger_warning", "logger_error", "resolve", "exists", "is_file"
}
text = {"type": "string"}
SCHEMA = {"type": "object", "required": ["usable", "reused", "signature", "imports", "goal", "solution"], "properties": {
    "usable": {"type": "boolean"}, "reused": {"type": "array", "items": text}, "signature": text, "imports": text, "goal": text, "solution": text}}
known = {}
for one in json.load(open(catalogue))["definitions"]:
    if one["kind"] in ("function", "method"):
        name = one["qualified_name"].removeprefix(one["module"] + ".")
        known.setdefault(f"{one['file']}::{name}", one)


def source_of(place):
    one = known[place]
    lines = pathlib.Path(snapshot, one["file"]).read_text().splitlines()
    return "\n".join(lines[one["lines"]["first"] - 1 : one["lines"]["last"]])[:3500]


def draft(row, new):
    listed = "\n\n".join(f"### {place}\n```python\n{source_of(place)}\n```" for places in row["reused"].values() for place in places)
    prompt = (prompts / ("draft-new-goal.md" if new else kind)).read_text().format(
        project=project, new=row["function"], source=row["source"][:9000], existing=listed)
    return {"from": row["function"], "new": new, "outcome": run(prompt, "/tmp", os.environ["REVIEW_MODEL"], tools="", schema=SCHEMA)}


rows = json.load(open(mined))
for row in rows:
    row["reused"] = {
        called: [p for p in places if p in known and not p.split(".")[-1].split("::")[-1].startswith("_")]
        for called, places in row["reused"].items() if called.lstrip(".") not in BUILTIN
    }
    row["reused"] = {c: p for c, p in row["reused"].items() if p}
random.Random(f"20261223{project}").shuffle(rows)
home = lambda place: place.split("::")[0]
candidates, uses = [], collections.Counter()
for row in rows:
    others = [c for c, places in row["reused"].items() if all(home(p) != home(row["function"]) for p in places)]
    fresh = [c for c in others if uses[c] == 0]
    if row["lines"] >= 5 and fresh and len(candidates) < int(wanted):
        candidates.append((row, False))
        uses.update(others)
fillers = [r for r in rows if not r["reused"] and 8 <= r["lines"] <= 45 and "self" not in r["source"].split(")")[0]][: int(wanted_new)]
candidates += [(r, True) for r in fillers]
print(project, "candidates", len(candidates), flush=True)
with concurrent.futures.ThreadPoolExecutor(int(parallel)) as pool:
    drafts = list(pool.map(lambda c: draft(*c), candidates))
json.dump(drafts, open(out, "w"), indent=1)
good = [d for d in drafts if (d["outcome"]["result"] or {}).get("structured_output", {}).get("usable")]
print(project, "drafts", len(drafts), "usable", collections.Counter((d["new"], len(d["outcome"]["result"]["structured_output"]["reused"])) for d in good))
