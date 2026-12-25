"""Print the results of the second step from runs/ (and from kept-files.jsonl, when the kept files have been read). usage: python3 count.py"""

import json
import re
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

WAYS = ("plain", "told-file")
LIMITS = {"broken rules in all plain runs": 6, "programs with a broken rule": 3}


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def smooth(text):
    return re.sub(r"[\s*_>|-]+", " ", text)


def word_for_word(run):
    """The text files of the final program, and the share of the requests' sentences that stand in them. The instruction file counts with what was added to it."""

    def git(*command):
        return subprocess.run(["git", *command], cwd=clone, capture_output=True, encoding="utf-8", check=True).stdout

    with tempfile.TemporaryDirectory() as clone:
        subprocess.run(["git", "clone", "-q", str((run / "program.bundle").resolve()), clone], check=True, capture_output=True)
        first = set(git("show", git("rev-list", "--max-parents=0", "HEAD").strip() + ":CLAUDE.md").splitlines())
        names = [n for n in git("ls-files").splitlines() if n.endswith((".md", ".txt", ".rst"))]
        texts = {n: "\n".join(line for line in (Path(clone) / n).read_text(encoding="utf-8").splitlines() if n != "CLAUDE.md" or line not in first) for n in names}
    kept = {n: smooth(t) for n, t in texts.items() if t.strip()}
    asked = ["\n".join(p["prompt"].split("\n\n")[1:-1]) for p in rows(run / "prompts.jsonl")]
    sentences = [s for text in asked for s in (smooth(part).strip() for part in re.split(r"(?<=[.:])\s|\n", text)) if len(s) >= 20]
    return {"text_files": sorted(kept), "sentences_word_for_word": round(sum(any(s in t for t in kept.values()) for s in sentences) / len(sentences), 2)}


def main():
    runs = {p.parent.name: json.loads(p.read_text()) for p in sorted(Path("runs").glob("*/run.json"))}
    counted = {name: run for name, run in runs.items() if run["outcome"].get("finished")}
    marks = rows(Path("kept-files.jsonl")) if Path("kept-files.jsonl").exists() else []
    each = {}
    for name, run in counted.items():
        verdicts, steps = rows(Path("runs") / name / "verdicts.jsonl"), rows(Path("runs") / name / "steps.jsonl")
        broken = {v["rule"]: v["sort"] for v in verdicts if not v["passed"]}
        each[name] = {"broken_rules": {rule: broken[rule] for rule in sorted(broken)}, "failing_tests": sum(not v["passed"] for v in verdicts), "tests": len(verdicts),
                      "requests": len(steps), "dollars": round(run["cost"], 2), "lines_of_code": steps[-1]["lines"]} | word_for_word(Path("runs") / name)
        found = Counter(m["mark"] for m in marks if m["run"] == name)
        if found:
            each[name]["requests_in_the_kept_file"] = dict(sorted(found.items()))
    numbers = {way: [len(e["broken_rules"]) for name, e in each.items() if counted[name]["solution"] == way] for way in WAYS}
    plain = numbers["plain"]
    print(json.dumps({
        "counted_runs": sorted(counted),
        "broken_rules": {way: sum(found) / len(found) if found else None for way, found in numbers.items()},
        "total": {way: sum(found) for way, found in numbers.items()}, "programs_with_a_broken_rule": {way: sum(n > 0 for n in found) for way, found in numbers.items()},
        "room": sum(plain) >= LIMITS["broken rules in all plain runs"] and sum(n > 0 for n in plain) >= LIMITS["programs with a broken rule"],
        "dollars": round(sum(run["cost"] for run in runs.values()), 2), "runs": each}, indent=1))


if __name__ == "__main__":
    main()
