"""Prepare the blind count of mistakes by cause. usage: blind.py <results folder> <work folder> <seed>

For each project <work>/<project>/ gets the requirements, the final programs under random letters without notes, tests and
instruction files, and for each program the hidden tests it fails. <work>/key.json says which letter is which run; it is not shown.
"""

import json
import random
import shutil
import string
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STEP = "step-20-either-output.jsonl"


def code_only(source, target):
    for path in source.rglob("*.py"):
        parts = path.relative_to(source).parts
        if parts[0] not in ("tests", "test") and not path.name.startswith(("test_", "conftest")):
            (target / Path(*parts)).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(path, target / Path(*parts))


def main():
    results, work, chance = Path(sys.argv[1]), Path(sys.argv[2]), random.Random(int(sys.argv[3]))
    key = {}
    for project in sorted(p.name for p in (HERE.parent / "projects").iterdir()):
        runs = sorted(r for r in results.glob(f"{project}-?-[0-9]") if (r / "record" / STEP).exists())
        chance.shuffle(runs)
        folder = work / project
        folder.mkdir(parents=True)
        shutil.copy(HERE.parent / "projects" / project / "requirements.md", folder)
        tests = {json.loads(line)["name"]: json.loads(line) for line in (HERE.parent / "projects" / project / "tests.jsonl").read_text().splitlines()}
        for letter, run in zip(string.ascii_uppercase, runs):
            key[f"{project}/{letter}"] = run.name
            code_only(run / "program", folder / letter)
            rows = [json.loads(line) for line in (run / "record" / STEP).read_text().splitlines()]
            failed = [tests[r["scenario"]] | {"first_wrong": r["first_wrong"]} for r in rows if not r["passed"]]
            (folder / f"{letter}-failed.jsonl").write_text("".join(json.dumps(f, ensure_ascii=False) + "\n" for f in failed))
    (work / "key.json").write_text(json.dumps(key, indent=1))


if __name__ == "__main__":
    main()
