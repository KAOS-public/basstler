"""Let the reader read each change, once for each way, in a folder of its own that holds the project before and after the change.

usage: run_readers.py CASES.json WORK OUT_FOLDER WAYS REPEAT PARALLEL [KEY...] (model from READER_MODEL)

WORK holds clones, trees and envs as built by ../../statement-alarm/setup/set_up.sh. The effects lists come from ../lists/KEY.md.
"""

import concurrent.futures
import hashlib
import json
import os
import pathlib
import random
import shutil
import subprocess
import sys

here = pathlib.Path(__file__).parent.resolve()
sys.path.insert(0, str(here))
from headless_agent import answered, run
from money import paid

ONE_READING = 0.40
"""Dollars: the $0.45 of a run without the $0.05 for the joining call."""
text = {"type": "string"}
REMARK = {"type": "object", "required": ["where", "situation", "before", "after", "because"], "properties": {k: text for k in ("where", "situation", "before", "after", "because")}}
LINE = {"type": "object", "required": ["line", "verdict", "why"], "properties": {
    "line": {"type": "integer"}, "verdict": {"enum": ["intended and announced", "no harm", "breaks something"]}, "why": text}}


def schema(way):
    """The answer asked for: the remarks, and with a list a verdict on each of its lines."""
    lines = {"lines": {"type": "array", "items": LINE}} if way.startswith("effects") else {}
    return {"type": "object", "required": [*lines, "remarks"], "properties": lines | {"remarks": {"type": "array", "maxItems": 3, "items": REMARK}}}


def git(repository, *arguments, **options):
    return subprocess.run(["git", "-C", repository, *arguments], capture_output=True, check=True, **options).stdout


def lay_out(case, work, folder):
    """Put the project before and after the change into the folder: no history, no instructions for agents."""
    repository, tree = work / "clones" / case["project"], work / "trees" / case["project"]
    built = [f for f in git(tree, "ls-files", "-o", "-i", "--exclude-standard", encoding="utf-8").splitlines() if f.endswith(".so") or ".egg-info/" in f or f.endswith("_version.py")]
    for name, commit in (("old", f"{case['change']}^1"), ("new", case["change"])):
        side = folder / name
        side.mkdir(parents=True)
        subprocess.run(["tar", "x", "-C", side], input=git(repository, "archive", commit), check=True)
        for file in built:
            if not (side / file).exists():
                (side / file).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(tree / file, side / file)
        for unwanted in ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", ".claude", ".agents", ".mcp.json"):
            for path in [*side.rglob(unwanted)]:
                shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink(missing_ok=True)


def one_run(case, way, repeat, work, out, code_commit):
    name = f"{way}-{case['key']}-{repeat}"
    target = out / name
    if (target / "run.json").exists():
        return name, "kept"
    kind = way.removesuffix("-alone")
    folder, box = work / "reading" / out.name / name, work / "boxes" / out.name / name
    for old in (folder, box):
        shutil.rmtree(old, ignore_errors=True)
    lay_out(case, work, folder)
    listed = here.parent / "lists" / f"{case['key']}.md"
    help_text, given = "", None
    if kind == "effects":
        given = listed.read_text(encoding="utf-8").strip()
        help_text = (here.parent / "prompts/effects.md").read_text(encoding="utf-8").replace("{list}", given) if given else ""
    elif kind == "examples":
        help_text = (here.parent / "prompts/examples.md").read_text(encoding="utf-8")
    diff = git(work / "clones" / case["project"], "diff", f"{case['change']}^1", case["change"], encoding="utf-8", errors="replace")
    prompt = (here.parent / "prompts/reader.md").read_text(encoding="utf-8")
    for place, value in (("{project}", case["project"]), ("{extra}", f"{help_text.strip()}\n\n" if help_text else ""), ("{message}", case["message"]), ("{diff}", diff)):
        prompt = prompt.replace(place, value, 1)
    options = {"schema": schema(way if help_text else "plain"), "extra": ["--restricted"], "timeout": 1500, "most": ONE_READING}
    if kind == "examples":
        box.mkdir(parents=True)
        server = {"command": sys.executable, "args": [str(here / "example_tool.py"), case["project"], str(work / "trees" / case["project"]), str(folder / "old"), str(folder / "new"), str(work / "envs" / case["project"]), str(box)]}
        options["extra"] += ["--mcp-config", json.dumps({"mcpServers": {"examples": server}})]
        options["allowed"] = "Read,Grep,Glob,mcp__examples__run"
    outcome = paid(f"{out.name}/{name}", ONE_READING + 0.05, lambda: run(prompt, folder, os.environ["READER_MODEL"], **options))
    result = outcome["result"] or {}
    stopped = result.get("subtype") == "error_max_budget_usd"
    valid = answered(outcome) or stopped
    if not valid:
        target = out.with_name(f"{out.name}-failed") / name
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)

    def clean(value):
        for path, shown in ((str(folder), "<folder>"), (str(box), "<box>"), (str(work), "<work>"), (str(here.parent), "<experiment>")):
            value = value.replace(path, shown)
        return value

    answer = result.get("structured_output") or {}
    remarks = answer.get("remarks", [])
    ran = [json.loads(line) for line in (box / "ran.jsonl").read_text().splitlines()] if (box / "ran.jsonl").exists() else []
    files = {
        "prompt": ("prompt.md", prompt),
        "raw_answers": ("answer.json", json.dumps(outcome, indent=1)),
        "decisions": ("decisions.jsonl", "".join(json.dumps({"decision": f"remark on {r['where']}", "because": r["because"] or "no reason given"}) + "\n" for r in remarks) or json.dumps({"decision": "no remark", "because": "stopped at its money" if stopped else "the reader found no broken behaviour"}) + "\n"),
    } | ({"examples": ("examples.jsonl", "".join(json.dumps(r) + "\n" for r in ran))} if kind == "examples" else {})
    record = {"code_commit": code_commit, "solution": way, "case": case["key"], "seed": repeat, "cost": result.get("total_cost_usd"), "outcome": {
        "remarks": len(remarks), "stopped_at_its_money": stopped, "seconds": outcome["seconds"], "steps": len(outcome["steps"]), "list_was_empty": given == "" if kind == "effects" else None,
        "ran": {side: sum(r["side"] == side for r in ran) for side in ("old", "new")} if kind == "examples" else None}, "files": {}}
    for part, (file, content) in files.items():
        data = clean(content).encode()
        (target / file).write_bytes(data)
        record["files"][part] = {"path": file, "sha256": hashlib.sha256(data).hexdigest()}
    (target / "run.json").write_text(json.dumps(record, indent=1) + "\n")
    shutil.rmtree(folder)
    shutil.rmtree(box, ignore_errors=True)
    return name, result.get("subtype") if valid else f"FAILED {result.get('subtype')} {str(result.get('result'))[:200]}", outcome["seconds"], result.get("total_cost_usd"), len(remarks), len(ran)


if __name__ == "__main__":
    cases, work, out, ways, repeat, parallel, *keys = sys.argv[1:]
    cases, work, out = json.load(open(cases)), pathlib.Path(work).resolve(), pathlib.Path(out).resolve()
    code_commit = git(here, "rev-parse", "HEAD", encoding="utf-8").strip()
    jobs = [(c, w) for c in cases if not keys or c["key"] in keys for w in ways.split(",")]
    random.Random(int(repeat)).shuffle(jobs)
    with concurrent.futures.ThreadPoolExecutor(int(parallel)) as pool:
        for future in concurrent.futures.as_completed([pool.submit(one_run, c, w, int(repeat), work, out, code_commit) for c, w in jobs]):
            print(*(("FAILED", repr(future.exception())) if future.exception() else future.result()), flush=True)
