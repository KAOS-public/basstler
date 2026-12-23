"""Tables of the results. usage: analyse.py <results folder> [<round>...]   e.g. analyse.py results 1 2"""

import io
import itertools
import json
import sys
import tokenize
from collections import defaultdict
from math import comb
from pathlib import Path
from statistics import mean

RESULTS = Path(sys.argv[1])
ROUNDS = sys.argv[2:] or ["1"]
ARMS = "ANP"
PAIRS = (("N", "A"), ("N", "P"), ("P", "A"))


def causes():
    """Mistakes by cause of every run: (counted, open to two readings, their texts). A program without a causes file has no failing test."""
    found = {}
    for number in ROUNDS:
        folder = RESULTS / "causes" / f"round-{number}"
        for place, run in json.loads((folder / "key.json").read_text()).items():
            project, letter = place.split("/")
            path = folder / f"{project}.json"
            listed = json.loads(path.read_text())[letter] if path.exists() else []
            found[run] = [c for c in listed if not c["open"]], [c for c in listed if c["open"]]
    return found


def rows(run, name):
    return [json.loads(line) for line in (run / "record" / name).read_text().splitlines()]


def left_behind(program):
    """What the next developer finds: files of notes, their words, and lines of docstrings and comments."""
    notes = [p for p in program.rglob("*") if p.is_file() and p.suffix.lower() in (".md", ".txt", ".rst")]
    instructions = (program / "CLAUDE.md").read_text() if (program / "CLAUDE.md").exists() else ""
    told = 0
    for path in program.rglob("*.py"):
        parts = path.relative_to(program).parts
        if parts[0] in ("tests", "test") or path.name.startswith(("test_", "conftest")):
            continue
        for token in tokenize.generate_tokens(io.StringIO(path.read_text()).readline):
            if token.type == tokenize.COMMENT:
                told += 1
            elif token.type == tokenize.STRING and token.string.startswith(('"""', "'''")) and token.line.strip().startswith(('"""', "'''")):
                told += token.end[0] - token.start[0] + 1
    return {"notes files": sum(p.name != "CLAUDE.md" for p in notes), "words of notes": sum(len(p.read_text().split()) for p in notes if p.name != "CLAUDE.md"),
            "words of the instruction file": len(instructions.split()), "lines of docstrings and comments": told}


def sign_test(differences):
    less, more = sum(d < 0 for d in differences), sum(d > 0 for d in differences)
    count = less + more
    p = min(1, 2 * sum(comb(count, k) for k in range(min(less, more) + 1)) / 2**count) if count else 1
    return less, more, len(differences) - count, p


def permutation(values, left, right):
    """Exact two-sided permutation test of the runs within programs, on the sum of the differences."""
    sums = {0: 1}
    observed = 0
    for project in {k[0] for k in values}:
        a, b = values[project, left], values[project, right]
        both = a + b
        observed += sum(a) - sum(b)
        options = [2 * sum(chosen) - sum(both) for chosen in itertools.combinations(both, len(a))]
        new = defaultdict(int)
        for total, ways in sums.items():
            for option in options:
                new[total + option] += ways
        sums = new
    return sum(w for t, w in sums.items() if abs(t) >= abs(observed)) / sum(sums.values())


def main():
    runs = sorted(p for n in ROUNDS for p in (RESULTS / f"round-{n}").iterdir())
    found = causes()
    projects = sorted({r.name.split("-")[0] for r in runs})
    counted, other_output, facts = defaultdict(list), defaultdict(list), defaultdict(lambda: defaultdict(list))
    for run in runs:
        project, arm, _ = run.name.split("-")
        counted[project, arm].append(len(found[run.name][0]))
        steps = [json.loads((run / "record" / f"step-{s:02d}.json").read_text()) for s in range(1, 21)]
        final = rows(run, "step-20-either-output.jsonl")
        first = rows(run, "step-20-scenarios.jsonl")
        other_output[project, arm].append(int(any(new["passed"] and not old["passed"] for new, old in zip(final, first))))
        values = {"failing tests, %": 100 * mean(not r["passed"] for r in final), "failing tests as first judged, %": 100 * mean(not r["passed"] for r in first),
                  "places with two readings": len(found[run.name][1]),
                  "dollars": sum((s["dollars"] or 0) + s["dollars_of_lost_attempts"] for s in steps), "output tokens, thousands": sum(s["output_tokens"] or 0 for s in steps) / 1000,
                  "input tokens, millions": sum(s["input_tokens"] or 0 for s in steps) / 1e6, "minutes": sum(s["seconds"] for s in steps) / 60,
                  "lines of code": steps[-1].get("lines"), "lines touched in tests": sum(s["tests_lines_touched"] for s in steps)} | left_behind(run / "program")
        for name, value in values.items():
            facts[name][arm].append(value)
    print("| mistakes by cause | " + " | ".join(ARMS) + " |\n|---|---|---|---|")
    for project in projects:
        print(f"| {project} | " + " | ".join(", ".join(map(str, counted[project, arm])) for arm in ARMS) + " |")
    print("| mean of the programs | " + " | ".join(f"{mean(mean(counted[p, arm]) for p in projects):.2f}" for arm in ARMS) + " |")
    print("\n| against | fewer mistakes | more | equal | sign test p | permutation p |\n|---|---|---|---|---|---|")
    for left, right in PAIRS:
        less, more, equal, p = sign_test([mean(counted[x, left]) - mean(counted[x, right]) for x in projects])
        print(f"| {left} against {right} | {less} | {more} | {equal} | {p:.4g} | {permutation(counted, left, right):.4g} |")
    print("\nWith the first verdicts, where a message on the other output is one more mistake:\n")
    first = {k: [c + o for c, o in zip(v, other_output[k])] for k, v in counted.items()}
    print("| mistakes by cause | " + " | ".join(ARMS) + " |\n|---|---|---|---|")
    for project in projects:
        print(f"| {project} | " + " | ".join(", ".join(map(str, first[project, arm])) for arm in ARMS) + " |")
    print("| mean of the programs | " + " | ".join(f"{mean(mean(first[p, arm]) for p in projects):.2f}" for arm in ARMS) + " |")
    print("\n| against | fewer mistakes | more | equal | sign test p | permutation p |\n|---|---|---|---|---|---|")
    for left, right in PAIRS:
        less, more, equal, p = sign_test([mean(first[x, left]) - mean(first[x, right]) for x in projects])
        print(f"| {left} against {right} | {less} | {more} | {equal} | {p:.4g} | {permutation(first, left, right):.4g} |")
    print("\n| mean per run | " + " | ".join(ARMS) + " |\n|---|---|---|---|")
    for name, by_arm in facts.items():
        print(f"| {name} | " + " | ".join(f"{mean(by_arm[arm]):.3g}" for arm in ARMS) + " |")
    print("\nThe mistakes:\n")
    for run in runs:
        for cause in found[run.name][0] + found[run.name][1]:
            print(f"- {run.name}, requirement {cause['rule']}, {cause['kind']}{', two readings' if cause['open'] else ''}: {cause['cause']}")


if __name__ == "__main__":
    main()
