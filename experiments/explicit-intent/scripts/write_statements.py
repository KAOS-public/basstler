"""Have a language model state every public function of a snapshot, a few functions of one file at a time.

usage: write_statements.py CATALOGUE.json SNAPSHOT_FOLDER PROJECT OUT_FOLDER PARALLEL [FILE_PREFIX ...]
"""

import concurrent.futures
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from headless_agent import run

catalogue, snapshot, project, out, parallel, *prefixes = sys.argv[1:]
snapshot, out = pathlib.Path(snapshot), pathlib.Path(out)
PROMPT = (pathlib.Path(__file__).parent.parent / "prompts" / "write-statements.md").read_text()
text = {"type": "string"}
condition = {"type": "array", "items": {"type": "object", "required": ["text", "condition"], "properties": {"text": text, "condition": text}}}
EFFECTS = ["reads files", "writes files", "runs a program", "uses the network", "changes its object", "changes an argument", "writes output"]
SCHEMA = {"type": "object", "required": ["statements"], "properties": {"statements": {"type": "array", "items": {
    "type": "object", "required": ["function", "purpose", "needs", "outcomes", "raises", "effects"],
    "properties": {"function": text, "purpose": text, "needs": condition, "outcomes": condition,
                   "raises": {"type": "array", "items": text}, "effects": {"type": "array", "items": {"enum": EFFECTS}}}}}}}


def public_functions():
    by_file = {}
    for one in json.load(open(catalogue))["definitions"]:
        if one["kind"] not in ("function", "method") or one["name"].startswith("_"):
            continue
        if not any(one["file"].startswith(p) for p in prefixes) or "/tests/" in one["file"]:
            continue
        name = one["qualified_name"].removeprefix(one["module"] + ".")
        by_file.setdefault(one["file"], {})[name] = one["lines"]
    return by_file


def write(job):
    number, file, names = job
    target = out / f"{file.replace('/', '__')}-{number}.json"
    if target.exists():
        return
    lines = (snapshot / file).read_text().splitlines()
    source = "\n".join(lines)
    if len(source) > 120000:
        first, last = min(s["first"] for s in names.values()), max(s["last"] for s in names.values())
        source = "\n".join(lines[:80] + ["..."] + lines[first - 1 : last])
    prompt = PROMPT.format(project=project, file=file, source=source, functions="\n".join(names))
    outcome = run(prompt, "/tmp", model=os.environ["WRITER_MODEL"], tools="", schema=SCHEMA)
    target.write_text(json.dumps(outcome, indent=1))


jobs = []
for file, names in public_functions().items():
    items = sorted(names.items(), key=lambda i: i[1]["first"])
    jobs += [(i // 20, file, dict(items[i : i + 20])) for i in range(0, len(items), 20)]
print(len(jobs), "requests", flush=True)
with concurrent.futures.ThreadPoolExecutor(int(parallel)) as pool:
    for future in concurrent.futures.as_completed([pool.submit(write, j) for j in jobs]):
        if future.exception():
            print("FAILED", repr(future.exception()), flush=True)
print("done")
