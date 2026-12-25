"""Run the added cases on every saved final program and count again. usage: run.py   (from anywhere)

Writes answers.json and prints the tables. The programs run in copies, so the results stay as they are.
"""

import json
import os
import shutil
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
EXPERIMENT = HERE.parent.parent
os.environ["MESSAGE_ON_EITHER_OUTPUT"] = "1"
sys.dont_write_bytecode = True
sys.path.insert(0, str(EXPERIMENT / "harness"))
sys.argv = ["analyse.py", str(EXPERIMENT / "results"), "1", "2"]
import analyse  # noqa: E402
import hidden_tests  # noqa: E402


def answers(case):
    """The answer of the reference and of each run's final program."""
    project = case["project"]
    programs = {"reference": EXPERIMENT / "reference" / project}
    programs |= {f"{project}-{arm}-{n}": EXPERIMENT / "results" / f"round-{n}" / f"{project}-{arm}-{n}" / "program" for arm in "ANP" for n in (1, 2)}
    found = {}
    for name, program in programs.items():
        with tempfile.TemporaryDirectory() as copy:
            shutil.copytree(program, copy, dirs_exist_ok=True)
            found[name] = hidden_tests.command_line(copy, [case], 20)[0]
    return found


def table(title, counted):
    projects = sorted({project for project, _ in counted})
    print(f"\n{title}\n\n| program | A | N | P |\n|---|---|---|---|")
    for project in projects:
        print(f"| {project} | " + " | ".join(", ".join(map(str, counted[project, arm])) for arm in "ANP") + " |")
    print("| **sum** | " + " | ".join(str(sum(sum(counted[p, arm]) for p in projects)) for arm in "ANP") + " |\n")
    for left, right in analyse.PAIRS:
        less, more, equal, p = analyse.sign_test([mean(counted[x, left]) - mean(counted[x, right]) for x in projects])
        print(f"- {left} against {right}: fewer in {less}, more in {more}, equal in {equal}, p = {p:.4g}")


def main():
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    listed = []
    for case in cases:
        found = answers(case)
        listed.append({"name": case["name"], "status": case["status"], "expect": case["expect"], "answers": found})
        print(f"\n{case['name']} ({case['status']}), expected {case['expect']}")
        for name, answer in found.items():
            print(f"  {name:12} {'as expected' if answer == case['expect'] else 'differs    '} {answer}")
    (HERE / "answers.json").write_text(json.dumps(listed, indent=1) + "\n", encoding="utf-8")

    old = defaultdict(list)
    for run, (mistakes, _) in sorted(analyse.causes().items(), key=lambda item: item[0][-1]):
        project, arm, _ = run.split("-")
        old[project, arm].append(len(mistakes))

    def with_statuses(*statuses):
        new = {key: list(values) for key, values in old.items()}
        for case, result in zip(cases, listed):
            if case["status"] in statuses:
                for (project, arm), values in new.items():
                    if project == case["project"]:
                        for place in range(2):
                            values[place] += result["answers"][f"{project}-{arm}-{place + 1}"] != case["expect"]
        return new

    table("Old", old)
    table("New: case 1 added", with_statuses("counted"))
    table("Only to show how much hangs on the open case: case 2 added too", with_statuses("counted", "unclear"))


if __name__ == "__main__":
    main()
