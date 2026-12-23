"""Lay out, for every mistake, what the session that first made it could read. usage: rule_in_reach.py <results folder> <round> <work folder>

<work>/<number>/before/ is the program as the run held it before that session, <work>/<number>/sentence/ the same for the run with the
sentence, and <work>/mistakes.json lists the mistakes with the first requirement after which one of their tests failed.
"""

import json
import subprocess
import sys
from pathlib import Path


def state(run, step, target):
    """Unpack the program after a step; 0 is the start."""
    clone = target.parent / "clone"
    subprocess.run(["git", "clone", "-q", str((run / "program.bundle").resolve()), str(clone)], check=True)
    commits = subprocess.run(["git", "log", "--format=%H", "--reverse", "--all"], cwd=clone, capture_output=True, encoding="utf-8", check=True).stdout.split()
    target.mkdir()
    subprocess.run(f"git archive {commits[step]} | tar -x -C '{target.resolve()}'", shell=True, cwd=clone, check=True)
    subprocess.run(["rm", "-rf", str(clone)], check=True)


def main():
    results, number, work = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    folder = results / "causes" / f"round-{number}"
    listed = []
    for place, name in sorted(json.loads((folder / "key.json").read_text()).items(), key=lambda pair: pair[1]):
        project, letter = place.split("/")
        path = folder / f"{project}.json"
        for cause in json.loads(path.read_text())[letter] if path.exists() else []:
            run = results / f"round-{number}" / name
            failed = [s for s in range(1, 21) for line in (run / "record" / f"step-{s:02d}-scenarios.jsonl").read_text().splitlines()
                      if (row := json.loads(line))["scenario"] in cause["tests"] and not row["passed"]]
            entry = {"number": len(listed) + 1, "run": name, "rule": cause["rule"], "went_wrong_at": min(failed), "mistake": cause["cause"], "kind": cause["kind"], "tests": cause["tests"]}
            target = work / str(entry["number"])
            target.mkdir(parents=True)
            state(run, entry["went_wrong_at"] - 1, target / "before")
            state(results / f"round-{number}" / f"{project}-N-{number}", entry["went_wrong_at"] - 1, target / "sentence")
            listed.append(entry)
    (work / "mistakes.json").write_text(json.dumps(listed, indent=1))


main()
