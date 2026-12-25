"""Run the checks of the rules on a program. usage: run_checks.py <program folder>    at the end of a session, may refuse it
       run_checks.py <program folder> --list          prints one verdict per check and refuses nothing

Each check stands in checks.jsonl beside this file: {"name", "request", "rule", "calls", "expect"}. The program is run in a copy.
A report of each look goes to <program folder>/checks/report-<n>.json. After ROUNDS refusals the change is kept as it is.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import answers  # noqa: E402

ROUNDS = 3
SHOWN = 8


def verdicts(program):
    kind = answers.KINDS[json.loads((HERE / "project.json").read_text())["kind"]]
    checks = [json.loads(line) for line in (HERE / "checks.jsonl").read_text(encoding="utf-8").splitlines()]

    def verdict(check):
        try:
            found = kind(copy, check["calls"], 0)
        except subprocess.TimeoutExpired:
            found = ["timeout"]
        wrong = next((i for i, e in enumerate(check["expect"]) if i >= len(found) or not answers.same(e, found[i])), None)
        row = {"name": check["name"], "request": check["request"], "rule": check["rule"], "passed": wrong is None}
        if wrong is not None:
            row |= {"calls": check["calls"][: wrong + 1], "right": check["expect"][wrong], "found": found[wrong] if wrong < len(found) else found[-1:]}
        return row

    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "program"
        shutil.copytree(program, copy, ignore=shutil.ignore_patterns(".git", "checks"))
        with ThreadPoolExecutor(4) as pool:
            return list(pool.map(verdict, checks))


def message(broken):
    lines = [f"{len(broken)} checks of the rules fail after your change."]
    for row in broken[:SHOWN]:
        lines += ["", f"Check \"{row['name']}\", from requirement {row['request']}: {row['rule']}", "calls: " + json.dumps(row["calls"], ensure_ascii=False)[:3000],
                  "right answer to the last call: " + json.dumps(row["right"], ensure_ascii=False)[:1500], "your program's: " + json.dumps(row["found"], ensure_ascii=False)[:1500]]
    if len(broken) > SHOWN:
        lines += ["", f"{len(broken) - SHOWN} more fail: " + "; ".join(r["name"] for r in broken[SHOWN:])]
    return "\n".join([*lines, "", "Repair the program so that the rules hold. If a check is wrong, say why in checks/objections.md, with its name."])


def main():
    program = Path(sys.argv[1]).resolve()
    rows = verdicts(program)
    if "--list" in sys.argv:
        print("\n".join(json.dumps(r, ensure_ascii=False) for r in rows))
        return
    reports = len(list((program / "checks").glob("report-*.json")))
    (program / "checks" / f"report-{reports + 1}.json").write_text(json.dumps(rows, ensure_ascii=False))
    broken = [r for r in rows if not r["passed"]]
    if broken and reports < ROUNDS:
        print(message(broken), file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
