"""Join both passes with the author's own check of every upheld claim, and count.

Run from this folder; writes findings.json.
"""

import json
import math
import pathlib

CHECKED = {
    # (pull request, existing function): (is it a rebuild, whole function or a part, where the existing one is, note)
    ("basstler-413", "CurrentCheckout.published_branches"): (True, "part", "another file", "8 lines ask git whether a remote has a branch"),
    ("icalendar-1450", "Contentline.parts"): (False, "", "", "an extraction: after the pull request the old method calls the new one"),
    ("icalendar-1472", "q_split"): (True, "whole", "another file", "finds the first colon outside quotes"),
    ("icalendar-1615", "single_string_property"): (True, "part", "another file", "3 lines; the old definition of the same property already used it, so the author knew it"),
    ("icalendar-2057", "vCalAddress.__eq__"): (True, "whole", "same class", "compares an address ignoring case and mailto:"),
    ("packaging-1267", "_apply_prereleases_filter"): (True, "part", "another file", "three branches of the pre-release policy, near copy"),
    ("packaging-1267", "resolve_prereleases"): (True, "whole", "another file", "same three-way rule"),
    ("packaging-1473", "VersionRange.is_subset"): (True, "part", "same class", "4 lines spell out the slow path"),
    ("pypdf-4138", "_get_page_resources"): (True, "whole", "same file", "same steps for another key; needs three parameters"),
    ("sqlfluff-9606", "ParseContext.increment_parse_nodes"): (True, "part", "another file", "limit check and its error text"),
    ("sqlfluff-9606", "trim_non_code_segments"): (True, "part", "another file", "two loops that find where code starts and ends"),
}


def interval(hits, total, z=1.96):
    """The 95% Wilson interval of a share."""
    share = hits / total
    middle = share + z * z / (2 * total)
    spread = z * math.sqrt(share * (1 - share) / total + z * z / (4 * total * total))
    return [round((middle + sign * spread) / (1 + z * z / total), 3) for sign in (-1, 1)]


sample = json.loads(pathlib.Path("sample.json").read_text())
found, passes, claims = {}, {}, {}
for name in ("refutations", "refutations-second"):
    for path in sorted(pathlib.Path(name).glob("*.json")):
        saved = json.loads(path.read_text())
        claims[name] = claims.get(name, 0) + 1
        if not saved["result"]["structured_output"]["claim_holds"]:
            continue
        key = (path.stem.rsplit("-", 1)[0], saved["finding"]["existing"].split("::")[-1])
        found.setdefault(key, {"question": saved["finding"]["question"], "added": saved["finding"]["added"], "existing": saved["finding"]["existing"], "passes": []})["passes"].append(name)
rows = []
for key, finding in found.items():
    rebuilt, part, where, note = CHECKED[key]
    rows.append({"pull request": key[0], **finding, "rebuilt": rebuilt, "part": part, "where": where, "note": note})
    if rebuilt:
        for name in finding["passes"]:
            passes.setdefault(name, set()).add(key[0])
pulls = {r["pull request"] for r in rows if r["rebuilt"]}
far = {r["pull request"] for r in rows if r["rebuilt"] and r["where"] == "another file" and "author knew" not in r["note"]}
total = len(sample["pull_requests"])
looked = sum(t["looked at"] for t in sample["totals"].values())
both = passes["refutations"] & passes["refutations-second"]
summary = {
    "pull requests judged": total,
    "drawn at random to find them": looked,
    "claims made per pass": claims,
    "pull requests with a rebuild": sorted(pulls),
    "share": [len(pulls) / total, interval(len(pulls), total)],
    "share of all drawn": [round(len(pulls) / looked, 3), interval(len(pulls), looked)],
    "with the existing code in another file": sorted(far),
    "share in another file": [len(far) / total, interval(len(far), total)],
    "found by each pass": {k: len(v) for k, v in passes.items()},
    "found by both": len(both),
    "estimate with those both passes missed (Lincoln-Petersen)": round(len(passes["refutations"]) * len(passes["refutations-second"]) / len(both), 1),
}
pathlib.Path("findings.json").write_text(json.dumps({"summary": summary, "findings": rows}, indent=1))
print(json.dumps(summary, indent=1))
for r in rows:
    if r["rebuilt"]:
        print("-", r["pull request"], "|", r["question"], "|", r["existing"].split("::")[-1], "|", r["where"])
