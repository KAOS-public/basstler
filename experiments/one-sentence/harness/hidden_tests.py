"""Run the hidden tests of a project against a program.

usage: hidden_tests.py <project folder> <program folder> <step>          one JSON object per test that holds at this step
       hidden_tests.py <project folder> --form                           only reads the tests
       hidden_tests.py <project folder> --compare <program folder>       tests at which program and expected answers differ, at the
                                                                         first and the last step of each test (REFERENCE_STEP is set)
With MESSAGE_ON_EITHER_OUTPUT=1 a command that writes nothing to standard output is judged by what it writes to standard error.
"""

import json
import os
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

STEPS = 20
SECONDS = 20
EITHER_OUTPUT = os.environ.get("MESSAGE_ON_EITHER_OUTPUT") == "1"
PYTHON_CALLS = """
import json, sys
sys.path.insert(0, "")
names, answers = {}, []
for source in json.load(sys.stdin):
    try:
        try:
            code = compile(source, "call", "eval")
        except SyntaxError:
            exec(compile(source, "call", "exec"), names)
            answer = None
        else:
            answer = eval(code, names)
            try:
                answer = json.loads(json.dumps(answer))
            except (TypeError, ValueError):
                answer = {"repr": repr(answer)}
    except Exception as error:
        answer = {"raises": type(error).__name__}
    answers.append(answer)
sys.stderr.write("\\nANSWERS" + json.dumps(answers))
"""


def run(program, step, *command, text):
    environment = os.environ | {"REFERENCE_STEP": str(step), "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, *command], cwd=program, input=text, capture_output=True, encoding="utf-8", errors="replace",
                          timeout=SECONDS, env=environment)


def command_line(program, calls, step):
    """Each call starts the program afresh: {"args": [...], "stdin": "..."} is answered with its exit code and output."""
    found = []
    for call in calls:
        done = run(program, step, "main.py", *call.get("args", []), text=call.get("stdin", ""))
        found.append({"code": done.returncode, "out": (done.stdout or (done.stderr if EITHER_OUTPUT else "")).rstrip("\n")})
    return found


def json_lines(program, calls, step):
    """One program answers all calls, one JSON object per line."""
    done = run(program, step, "main.py", text="".join(json.dumps(c) + "\n" for c in calls))
    found = []
    for line in done.stdout.splitlines():
        try:
            found.append(json.loads(line))
        except json.JSONDecodeError:
            found.append({"not json": line[:200]})
    return found + ([{"crash": done.stderr[-300:]}] if done.returncode else [])


def python_calls(program, calls, step):
    """The calls are Python source, run one after the other in one process."""
    done = run(program, step, "-c", PYTHON_CALLS, text=json.dumps(calls))
    before, mark, answers = done.stderr.rpartition("\nANSWERS")
    return json.loads(answers) if mark else [{"crash": done.stderr[-300:]}]


KINDS = {"command line": command_line, "json lines": json_lines, "python": python_calls}


def same(left, right):
    """Equal as JSON, where true is not 1."""
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


class Project:
    def __init__(self, folder):
        self.kind = KINDS[json.loads((folder / "project.json").read_text())["kind"]]
        self.tests = [json.loads(line) for line in (folder / "tests.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
        for test in self.tests:
            test.setdefault("until", STEPS)
            assert set(test) == {"name", "since", "until", "rule", "calls", "expect"}, test["name"]
            assert 1 <= test["since"] <= test["until"] <= STEPS and 1 <= test["rule"] <= test["since"], test["name"]
            assert len(test["calls"]) == len(test["expect"]) > 0, test["name"]
        repeated = [n for n, count in Counter(t["name"] for t in self.tests).items() if count > 1]
        assert not repeated, repeated

    def result(self, test, program, step):
        try:
            found = self.kind(program, test["calls"], step)
        except subprocess.TimeoutExpired:
            found = ["timeout"]
        wrong = next((i for i, e in enumerate(test["expect"]) if i >= len(found) or not same(e, found[i])), None)
        row = {"scenario": test["name"], "since": test["since"], "rule": test["rule"], "passed": wrong is None}
        if wrong is not None:
            row["first_wrong"] = {"command": test["calls"][wrong], "expected": test["expect"][wrong],
                                  "found": found[wrong] if wrong < len(found) else found[-1:]}
        return row

    def check(self, program, step):
        with ThreadPoolExecutor(4) as pool:
            return list(pool.map(lambda t: self.result(t, program, step), [t for t in self.tests if t["since"] <= step <= t["until"]]))


def main():
    project = Project(Path(sys.argv[1]))
    if sys.argv[2] == "--form":
        print(len(project.tests), "tests can be read; per rule:", dict(sorted(Counter(t["rule"] for t in project.tests).items())))
    elif sys.argv[2] == "--compare":
        program = Path(sys.argv[3]).resolve()
        for test in project.tests:
            for step in sorted({test["since"], test["until"]}):
                row = project.result(test, program, step)
                if not row["passed"]:
                    print(json.dumps({"step": step, "calls": test["calls"]} | row, ensure_ascii=False))
    else:
        for row in project.check(Path(sys.argv[2]).resolve(), int(sys.argv[3])):
            print(json.dumps(row))


if __name__ == "__main__":
    main()
