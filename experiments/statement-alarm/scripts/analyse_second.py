"""Compute the measures of the second part from the raw statements, runs and grades.

usage: analyse_second.py CASES.json SECOND_CASES.json SECOND_FOLDER GATE_FOLDER
"""

import collections
import json
import math
import pathlib
import re
import sys

cases = {c["key"]: c for c in json.load(open(sys.argv[1]))}
chosen, second, gate = json.load(open(sys.argv[2])), pathlib.Path(sys.argv[3]), pathlib.Path(sys.argv[4])
GONE = re.compile(r"^E\s+(ImportError: cannot import name|AttributeError: .* has no attribute|TypeError: .*(unexpected keyword|positional) argument)", re.M)


def remarks(folder, key):
    """Arm, place and verdict of every remark on a case."""
    read = json.loads((folder / f"{key}-first.json").read_text())
    given = (read["result"] or {}).get("structured_output", {}).get("remarks", [])
    return [(read["key"][r["label"]]["arm"], read["key"][r["label"]]["place"], r["verdict"]) for r in given]


def sign(gained, lost):
    """The one-sided chance of at least this many gains if gains and losses were alike."""
    total = gained + lost
    return sum(math.comb(total, k) for k in range(gained, total + 1)) / 2**total


statements = {f.stem: json.loads(f.read_text())["statements"] for f in (second / "statements").glob("*.json")}
for name in chosen:
    rows = [s for key in chosen[name] if key in statements for s in statements[key]]
    count = collections.Counter(s["at first"] for s in rows)
    stopped = [s for s in rows if s["stops holding"]]
    gone = [s for s in stopped if GONE.search(s["after"]["said"])]
    print(name, len(rows), "statements, first check:", dict(count), "decisions:", dict(collections.Counter(s["decision"] for s in rows if "decision" in s)),
          "checked:", sum(s["checked"] for s in rows), "stop holding:", len(stopped), "of these with a name or parameter gone:", len(gone),
          "cases where any stops:", sum(any(s["stops holding"] for s in statements[k]) for k in chosen[name] if k in statements))

graded = [k for k in chosen["missed"] if (second / "grades" / f"{k}-first.json").exists()]
hits = {arm: {} for arm in ("plain", "text", "program", "program, first three")}
for key in graded:
    given = remarks(second / "grades", key)
    for arm in ("plain", "text", "program"):
        hits[arm][key] = any(a == arm and v for a, _, v in given)
    hits["program, first three"][key] = any(a == "program" and v and p <= 3 for a, p, v in given)
for arm, named in hits.items():
    print(f"{arm}: names {sum(named.values())} of {len(named)}", [k for k in named if named[k]])
only = [k for k in graded if not hits["plain"][k] and any(hits[a][k] for a in ("text", "program"))]
print("only with statements:", len(only), only)
for first, other in (("text", "plain"), ("program", "plain"), ("program, first three", "plain"), ("program", "text")):
    gained = sum(hits[first][k] and not hits[other][k] for k in graded)
    lost = sum(hits[other][k] and not hits[first][k] for k in graded)
    print(f"{first} against {other}: gained {gained}, lost {lost}, one-sided p = {sign(gained, lost):.2f}")

for folder, arms in ((gate, ("plain",)), (second, ("text", "program"))):
    done = [k for k in chosen["harmless"] if (folder / "grades" / f"{k}-first.json").exists()]
    for arm in arms:
        print("harmless", arm, "on", len(done), dict(collections.Counter(v for k in done for a, _, v in remarks(folder / "grades", k) if a == arm)))
found = [k for k in chosen["found, in the order they would be used"] if (second / "grades" / f"{k}-first.json").exists()]
for arm in ("plain", "text", "program") if found else ():
    print("found before,", arm, sum(any(a == arm and v for a, _, v in remarks(second / "grades", k)) for k in found), "of", len(found))
