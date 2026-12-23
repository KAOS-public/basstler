"""Join what the model wrote with what the catalogue reads from the source: signature, file and lines.

usage: assemble_statements.py CATALOGUE.json RAW_FOLDER OUT.json FILE_PREFIX
"""

import json
import pathlib
import sys

catalogue, raw, out, prefix = sys.argv[1:]
definitions = json.load(open(catalogue))["definitions"]
file_of = {one["file"].replace("/", "__"): one["file"] for one in definitions}
written, cost, seconds, tokens = {}, 0, 0, 0
for path in sorted(pathlib.Path(raw).glob("*.json")):
    outcome = json.loads(path.read_text())
    result = outcome["result"]
    cost += result["total_cost_usd"]
    seconds += outcome["seconds"]
    tokens += result["usage"]["output_tokens"]
    file = file_of[path.stem.rsplit("-", 1)[0]]
    for one in (result["structured_output"] or {"statements": []})["statements"]:
        written[file, one["function"]] = one
statements, missing, seen = [], [], set()
for one in definitions:
    if one["kind"] not in ("function", "method") or one["name"].startswith("_") or "/tests/" in one["file"] or not one["file"].startswith(prefix):
        continue
    if any(d["text"].split(".")[-1] in ("overload", "setter", "deleter") for d in one["decorators"]):
        continue
    name = one["qualified_name"].removeprefix(one["module"] + ".")
    key = one["file"], name
    if key in seen:
        continue
    seen.add(key)
    if key not in written:
        missing.append(key)
        continue
    said = written[key]
    signature = one["signature"]
    returned = signature["returned_type"]
    statements.append({
        "name": name, "file": one["file"], "line": one["lines"]["first"], "lines": one["lines"]["last"] - one["lines"]["first"] + 1,
        "owner": name.rsplit(".", 1)[0] if "." in name else "",
        "decorators": [d["text"] for d in one["decorators"]],
        "parameters": [
            {"name": p["name"], "type": (p["declared_type"] or {}).get("text", ""), "default": p["default"]}
            for p in signature["parameters"] if not p["is_receiver"]
        ],
        "returns": (returned or {}).get("text", ""),
        "purpose": said["purpose"], "needs": said["needs"], "outcomes": said["outcomes"],
        "raises": said["raises"], "effects": said["effects"],
        "written_by": {"purpose, needs, outcomes, raises, effects": "language model", "types": "read from the source"},
    })
json.dump(statements, open(out, "w"), indent=1)
conditions = [c for s in statements for k in ("needs", "outcomes") for c in s[k]]
print(f"{len(statements)} statements, {len(missing)} missing, {len(conditions)} conditions, "
      f"{sum(bool(c['condition'].strip()) for c in conditions)} of them runnable; "
      f"cost {cost:.2f} dollars, {seconds:.0f} seconds of agent time, {tokens} tokens written")
print("missing", missing[:12])
