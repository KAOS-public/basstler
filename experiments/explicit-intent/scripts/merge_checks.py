"""Write into each statement what the checks found.

A condition is "contradicted" if one evaluated call made it false, "checked" if at least one
made it true and none false, else "unchecked". A need is contradicted when the function
returned normally although the need was false. The statement as a whole is contradicted when
all its evaluated outcomes are. The declared result type is judged apart, as "type_status".

usage: merge_checks.py STATEMENTS.json CHECK.json [CHECK.json ...]
"""

import collections
import json
import sys

path, *checks = sys.argv[1:]
statements = json.load(open(path))
counts = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
examples = {}
for check in checks:
    for place, parts in json.load(open(check))["counts"].items():
        if place == "checker errors":
            continue
        for part, entry in parts.items():
            for outcome, number in entry.items():
                if outcome.endswith(" example"):
                    examples.setdefault((place, part, outcome), number)
                else:
                    counts[place][part][outcome] += number
total = collections.Counter()
for one in statements:
    place = f"{one['file']}::{one['name']}"
    for kind in ("needs", "outcomes"):
        for index, condition in enumerate(one[kind]):
            entry = counts[place][f"{kind}.{index}"]
            condition["status"] = "contradicted" if entry["false"] else "checked" if entry["held"] else "unchecked"
            condition["calls"] = {k: entry[k] for k in ("held", "false", "error") if entry[k]}
            condition.pop("example", None)
            condition.pop("why", None)
            if entry["false"]:
                condition["example"] = examples.get((place, f"{kind}.{index}", "false example"), "")
            elif condition["status"] == "unchecked":
                condition["why"] = "not written as a condition" if not condition["condition"].strip() else "condition fails to run: " + examples.get((place, f"{kind}.{index}", "error example"), "")[:120] if entry["error"] else "no call reached it"
            total[kind, condition["status"]] += 1
    returned = counts[place]["returns.0"]
    one["type_status"] = "contradicted" if returned["false"] else "checked" if returned["held"] else "unchecked"
    said = [o["status"] for o in one["outcomes"]]
    if "contradicted" in said and "checked" not in said:
        one["status"] = "contradicted"
    else:
        one["status"] = "checked" if "checked" in said else "unchecked"
    total["type", one["type_status"]] += 1
    total["statement", one["status"]] += 1
json.dump(statements, open(path, "w"), indent=1)
for key, number in sorted(total.items()):
    print(*key, number)
