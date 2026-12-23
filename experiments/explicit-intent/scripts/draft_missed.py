"""Draft goals from upheld claims that a real author rebuilt what the snapshot already had.

usage: draft_missed.py GOALS_FOLDER WORK PARALLEL (WORK holds mine/, snap/ and cat_<project>.json; model from REVIEW_MODEL)
"""

import concurrent.futures
import json
import os
import pathlib
import sys

here = pathlib.Path(__file__).parent
sys.path.insert(0, str(here))
from headless_agent import run
from snapshot_source import source_in_snapshot

goals, work, parallel = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), int(sys.argv[3])
text = {"type": "string"}
SCHEMA = {"type": "object", "required": ["usable", "reused", "signature", "imports", "goal", "solution"], "properties": {
    "usable": {"type": "boolean"}, "reused": {"type": "array", "items": text}, "signature": text, "imports": text, "goal": text, "solution": text}}


def added_source(key, place):
    wanted = place.split("::")[-1].split(".")[-1]
    return next(a["source"] for a in added[key] if a["function"].split("::")[-1].split(".")[-1] == wanted)


stated = {p: {f"{o['file']}::{o['name']}" for o in json.loads((here.parent / "statements" / f"{p}.json").read_text())} for p in ("basstler", "pypdf")}
added, claims = {}, {}
for folder in (goals.parent / "step2", goals / "missed"):
    for pull in json.loads((folder / "sample.json").read_text())["pull_requests"]:
        added[pull["key"]] = pull["added"]
    for file in sorted((folder / "refutations").glob("*.json")):
        read = json.loads(file.read_text())
        claim, project = read["finding"], file.name.split("-")[0]
        if project in stated and read["result"]["structured_output"]["claim_holds"] and claim["existing"] in stated[project]:
            claims[file.stem] = (file.stem, project, claim)


def draft(one):
    stem, project, claim = one
    prompt = (here.parent / "prompts" / "draft-missed.md").read_text().format(
        project=project, new=claim["added"], source=added_source(stem.rsplit("-", 1)[0], claim["added"])[:9000],
        existing=claim["existing"], existing_source=source_in_snapshot(work, project, claim["existing"])[:5000], reason=claim["reason"])
    return {"claim": stem, "project": project, "from": claim["added"], "new": False, "outcome": run(prompt, "/tmp", os.environ["REVIEW_MODEL"], tools="", schema=SCHEMA)}


with concurrent.futures.ThreadPoolExecutor(parallel) as pool:
    drafts = list(pool.map(draft, claims.values()))
(goals / "drafts-missed.json").write_text(json.dumps(drafts, indent=1))
for one in drafts:
    said = one["outcome"]["result"]["structured_output"]
    print("##", one["claim"], said["usable"], said["reused"], "\n", said["signature"], "\n", said["goal"], "\n", said["solution"], "\n")
