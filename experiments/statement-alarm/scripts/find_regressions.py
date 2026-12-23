"""Find changes that broke something a later fix repaired, by running the fix's own tests on older commits.

usage: find_regressions.py CLONES WORK OUT_FOLDER FIXES_SINCE PROJECT [SHARD/SHARDS]
With DEEPER_THAN=<date> set, only fixes already looked at without a regression are tried again, on commits older than that date.

A test counts if it fails just before the fix and passes after it. If it passed at an older commit, a
bisection over the merged changes finds the one that broke it. Every state is the code of one commit with
the test files of the fix laid over it.
"""

import json
import os
import pathlib
import re
import subprocess
import sys
import xml.etree.ElementTree

clones, work, out, since, project, *shard = sys.argv[1:]
shard, shards = map(int, shard[0].split("/")) if shard else (0, 1)
extra = {"mypy": ["-n0"], "sqlfluff": ["-p", "no:sugar"], "pypdf": ["-m", "not enable_socket"]}.get(project, [])
FIXTURES = {
    "mypy": (r"test-data/unit/(check-[^/]*\.test)$", "mypy/test/testcheck.py"),
    "pylint": (r"tests/functional/.*/([^/]*)\.(?:py|txt)$", "tests/test_functional.py"),
}
"""The files that hold test cases as data, by project, and the test file that runs them."""
repo, tree = pathlib.Path(clones, project), pathlib.Path(work, "trees", f"{project}{shard or ''}")
python = pathlib.Path(work, "envs", project, "bin", "python")
report = pathlib.Path(work, f"{project}{shard}.xml")
environment = {"PYTHONPATH": f"{tree}/src:{tree}/hypothesis/src:{tree}"} | {k: v for k, v in os.environ.items() if not k.startswith(("BASSTLER_", "CLAUDE", "ANTHROPIC", "GH_", "GITHUB_"))}


def git(folder, *arguments):
    done = subprocess.run(["git", "-C", folder, *arguments], capture_output=True, encoding="utf-8", errors="replace")
    return done.stdout


def django_results(tests):
    """The outcome of Django's own test runner, in the same form."""
    labels = sorted({".".join(pathlib.PurePath(t).with_suffix("").parts[1:]) if "::" not in t else t.split("::")[1] for t in tests})
    try:
        done = subprocess.run([python, "tests/runtests.py", "-v", "2", "--parallel", "1", "--noinput", *labels],
                              cwd=tree, env=environment, capture_output=True, timeout=200)
    except subprocess.TimeoutExpired:
        return {}
    text, outcome = done.stderr.decode("utf-8", "replace"), {}
    for name, place, word in re.findall(r"^(\w+) \(([\w.]+)\)(?:\n[^\n]*?)? \.\.\. (ok|FAIL|ERROR|skipped)", text, re.M):
        outcome[f"django::{place}"] = {"outcome": {"ok": "passed", "skipped": "skipped"}.get(word, "failed"), "message": ""}
    for place, body in re.findall(r"^(?:FAIL|ERROR): \w+ \(([\w.]+)\)[^\n]*\n(.*?)(?=^={70}|^-{70}\nRan|\Z)", text, re.M | re.S):
        lines = [line for line in body.strip().splitlines() if line and not line.startswith((" ", "-", "Traceback"))]
        outcome[f"django::{place}"] = {"outcome": "failed", "message": "\n".join(lines)[:1500]}
    return outcome


def results(commit, fix, files, tests):
    """The outcome of every test, by its name, with the code of the commit and the test files of the fix."""
    git(tree, "checkout", "-q", "-f", "--detach", commit)
    git(tree, "clean", "-qfd", "-e", "*.egg-info", "-e", "*.so")
    git(tree, "checkout", "-q", fix, "--", *files)
    if project == "django":
        return django_results(tests)
    report.unlink(missing_ok=True)
    try:
        subprocess.run([python, "-m", "pytest", "-q", "-o", "junit_family=xunit1", "-o", f"cache_dir={work}/cache", f"--junitxml={report}", *extra, *tests],
                       cwd=tree, env=environment, capture_output=True, timeout=200)
    except subprocess.TimeoutExpired:
        return {}
    if not report.exists():
        return {}
    outcome = {}
    for case in xml.etree.ElementTree.parse(report).getroot().iter("testcase"):
        bad = [c for c in case if c.tag in ("failure", "error")]
        kind = "skipped" if case.find("skipped") is not None else "failed" if bad else "passed"
        file, owner = case.get("file") or "", case.get("classname") or ""
        inner = owner.removeprefix(file.removesuffix(".py").replace("/", ".")).strip(".")
        name = "::".join(filter(None, [file, *inner.split("."), case.get("name")]))
        if outcome.get(name, {}).get("outcome") == "failed":
            continue
        outcome[name] = {"outcome": kind, "message": (bad[0].get("message") or "")[:1500] if bad else ""}
    return outcome


NOT_CODE = re.compile(r"(^|/)(tests?|testing|docs?|examples?|benchmarks?|scripts|tools|ci)(/|$)|(^|/)(test_|conftest|setup\.py|noxfile)|_test\.py$|_version")
merged = [line.split("\t") for line in git(repo, "log", "--first-parent", "--format=%H%x09%cs%x09%s").splitlines()][:-1]
fixes = []
for place, (commit, date, title) in enumerate(merged):
    if date < since:
        break
    names = git(repo, "diff", "--name-only", "--diff-filter=AM", f"{commit}^1", commit).splitlines()
    files = [f for f in names if re.search(r"(^|/)tests?(/|$)|(^|/)test_|_test\.py$|^testing/|^test-data/", f) and not re.match(r"\.|examples?/", f)]
    source = [f for f in names if f.endswith(".py") and not NOT_CODE.search(f)]
    tests = [f for f in files if re.search(r"(^|/)(test_[^/]*|[^/]*_test)\.py$", f) or project == "django" and re.search(r"^tests/[^/]+/tests?\.py$", f)]
    selected = []
    if project in FIXTURES and not tests:
        pattern, runner = FIXTURES[project]
        cases = sorted({m[1] for f in files if (m := re.search(pattern, f))})
        tests, selected = ([runner], ["-k", " or ".join(cases)]) if cases else ([], [])
    if source and tests and len(names) <= 60:
        fixes.append((place, commit, date, title, files, tests, selected))
target = pathlib.Path(out, f"{project}-{shard}.json")
DEEPER = os.environ.get("DEEPER_THAN")
saved = json.loads(target.read_text()) if target.exists() else {}
for number, (place, fix, date, title, files, tests, selected) in list(enumerate(fixes))[shard::shards]:
    if (fix in saved) != bool(DEEPER) or DEEPER and (saved[fix]["regressions"] or not saved[fix].get("repaired") or "deeper" in saved[fix]):
        continue
    row = saved[fix] = {"date": date, "title": title, "tests": tests, "regressions": {}} | ({"deeper": DEEPER} if DEEPER else {})
    everything = [*tests, *selected]
    after = results(fix, fix, files, everything)
    row["ran"] = len(after)
    row["probed"] = {}
    broken = results(f"{fix}^1", fix, files, everything) if after else {}
    row["repaired"] = repaired = sorted(n for n, r in after.items() if r["outcome"] == "passed" and broken.get(n, {}).get("outcome") == "failed")
    named = repaired if len(repaired) <= 40 and not selected and all("::" in n for n in repaired) else everything
    seen, probes = {}, [place + 1 + step for step in (8, 25, 70, 200, 500, 1100) if place + 1 + step < len(merged)]
    if DEEPER:
        edge = next((n for n, m in enumerate(merged) if m[1] < DEEPER), len(merged))
        probes = [edge + step for step in (5, 150, 400, 900) if edge + step < len(merged)]

    def passing(position):
        if position not in seen:
            seen[position] = results(merged[position][0], fix, files, named)
        return {n for n in repaired if seen[position].get(n, {}).get("outcome") == "passed"}

    newest = place + 1
    for probe in probes if repaired else ():
        held = passing(probe)
        row["probed"][merged[probe][1]] = "passed" if held else "failed" if any(n in seen[probe] for n in repaired) else "did not run"
        if held:
            chosen, bad, good = sorted(held)[0], newest, probe
            while good - bad > 1:
                middle = (good + bad) // 2
                bad, good = (bad, middle) if chosen in passing(middle) else (middle, good)
            at = seen.get(bad) or results(merged[bad][0], fix, files, named)
            same = at.get(chosen, {}).get("message") == broken[chosen]["message"]
            fixed_here = [n for n in repaired if at.get(n, {}).get("outcome") == "failed" and n in passing(good)]
            row["regressions"][merged[bad][0]] = {"date": merged[bad][1], "title": merged[bad][2], "tests": fixed_here, "same failure": same,
                                                  "message": broken[chosen]["message"], "message at the change": at.get(chosen, {}).get("message")}
            break
        newest = probe
    target.write_text(json.dumps(saved, indent=1))
    print(project, number + 1, "/", len(fixes), date, "ran", len(after), "repaired", len(repaired), "REGRESSION" if row["regressions"] else "", flush=True)
