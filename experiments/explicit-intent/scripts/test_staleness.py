"""Change functions so that their statement turns false, and count how often the check notices.

usage: test_staleness.py PROJECT PYTHON SNAPSHOT CATALOGUE.json WORK OUT.json COUNT PARALLEL
"""

import concurrent.futures
import json
import os
import pathlib
import random
import shutil
import subprocess
import sys

here = pathlib.Path(__file__).parent.resolve()
sys.path.insert(0, str(here))
from headless_agent import run

project, python, snapshot, catalogue, work, out, count, parallel = sys.argv[1:]
snapshot, work, out = pathlib.Path(snapshot), pathlib.Path(work), pathlib.Path(out)
statements = json.load(open(here.parent / "statements" / f"{project}.json"))
text = {"type": "string"}
SCHEMA = {"type": "object", "required": ["false_version", "sentence", "harmless_version"], "properties": {"false_version": text, "sentence": text, "harmless_version": text}}
PROMPT = (here.parent / "prompts" / "make-false.md").read_text()
eligible = [s for s in statements if s["lines"] >= 5 and s["outcomes"] and not any("abstract" in d for d in s["decorators"])]
picked = random.Random(f"{os.environ.get('STALE_SEED', 'stale')}{project}").sample(eligible, int(count))


def check(one, version, folder):
    """The statement's conditions that a check of the changed project contradicts, and the tests that fail."""
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(snapshot, folder, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"))
    file = folder / one["file"]
    lines = file.read_text().splitlines()
    if version is not None:
        lines[one["line"] - 1 : one["line"] - 1 + one["lines"]] = version.strip("\n").splitlines()
        file.write_text("\n".join(lines) + "\n")
    single = folder / "one-statement.json"
    single.write_text(json.dumps([{**one, "lines": len((version or "").strip("\n").splitlines()) or one["lines"]}]))
    environment = {k: v for k, v in os.environ.items() if not k.startswith("BASSTLER_")}
    sources = [str(p) for p in folder.glob("packages/*/src")] if project == "basstler" else [str(folder)]
    environment |= {"STATEMENTS": str(single), "STATED_ROOT": str(folder), "PYTHONPATH": os.pathsep.join([str(here), *sources]), "CHECK_OUTPUT": str(folder / "check-tests.json")}
    if project == "pypdf":
        tests, options = ["tests"], ["-m", "not enable_socket and not external and not samples", "--timeout", "60"]
    else:
        tests, options = ["/".join(one["file"].split("/")[:2]) + "/tests"], []
    done = subprocess.run([python, "-m", "pytest", *tests, *options, "-p", "statement_checker", "-q", "-p", "no:cacheprovider"], cwd=folder, env=environment, capture_output=True, encoding="utf-8")
    failed = sorted(line.split(" - ")[0] for line in done.stdout.splitlines() if line.startswith(("FAILED", "ERROR")))
    roots = ",".join(f"{p.relative_to(folder)}/" for p in folder.glob("packages/*/src")) if project == "basstler" else ""
    environment["PYTHONPATH"] = os.pathsep.join(sources)
    subprocess.run([str(here / "run_generated.sh"), python, str(single), str(folder), roots, str(folder / "generated"), "1"], env=environment, capture_output=True)
    checks = [str(p) for p in (folder / "check-tests.json", folder / "generated" / "generated-0.json") if p.exists()]
    subprocess.run([sys.executable, str(here / "merge_checks.py"), str(single), *checks], capture_output=True, check=True)
    result = json.loads(single.read_text())[0]
    conditions = [{k: c.get(k) for k in ("text", "condition", "status", "calls", "why")} for kind in ("needs", "outcomes") for c in result[kind]]
    shutil.rmtree(folder)
    return {"conditions": conditions, "failed tests": failed, "last line": done.stdout.strip().splitlines()[-1:]}


def one_change(number, one):
    source = "\n".join((snapshot / one["file"]).read_text().splitlines()[one["line"] - 1 : one["line"] - 1 + one["lines"]])
    stated = "\n".join(f"afterwards: {o['text']}" for o in one["outcomes"])
    wrote = run(PROMPT.format(project=project, file=one["file"], source=source, purpose=one["purpose"], stated=stated), "/tmp", os.environ["REVIEW_MODEL"], tools="", schema=SCHEMA)
    versions = wrote["result"]["structured_output"]
    results = {name: check(one, version, work / f"stale-{project}-{number}-{name}") for name, version in (("unchanged", None), ("false", versions["false_version"]), ("harmless", versions["harmless_version"]))}
    before = {c["text"] for c in results["unchanged"]["conditions"] if c["status"] == "contradicted"}
    row = {"function": f"{one['file']}::{one['name']}", "status before": one["status"], "source": source, **versions, "results": results}
    for name in ("false", "harmless"):
        row[f"{name}: check noticed"] = [c["text"] for c in results[name]["conditions"] if c["status"] == "contradicted" and c["text"] not in before]
        row[f"{name}: tests noticed"] = sorted(set(results[name]["failed tests"]) - set(results["unchanged"]["failed tests"]))
    return row


with concurrent.futures.ThreadPoolExecutor(int(parallel)) as pool:
    rows = list(pool.map(lambda pair: one_change(*pair), enumerate(picked)))
out.write_text(json.dumps(rows, indent=1))
for row in rows:
    print(row["function"].split("::")[-1], "|", row["status before"], "| false noticed by check", bool(row["false: check noticed"]), "by tests", bool(row["false: tests noticed"]), "| harmless noticed by check", bool(row["harmless: check noticed"]), "by tests", bool(row["harmless: tests noticed"]))
