"""Asks the model for the merged version of the commented code, to find pull requests it may have seen in training.

Usage: test_memory.py CASES_FILE CLONES MEMORY_FOLDER

A line counts as remembered when it is in the merged version, not in the version shown, and longer than ten characters.
"""

from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from headless_agent import HERE, run
from select_pull_requests import git
from texts import around

SCHEMA = {
    "type": "object",
    "required": ["remembers", "lines"],
    "properties": {
        "remembers": {"enum": ["yes", "partly", "no"]},
        "lines": {"type": "array", "items": {"type": "string"}},
    },
}
"""The form of the answer."""


def ask(case: dict, clones: Path, folder: Path) -> tuple:
    """:return: What to print about one pull request."""
    target = folder / f"{case['key']}.json"
    if target.exists():
        return case["key"], "kept"
    clone = clones / case["repository"].replace("/", "_")
    pieces, before, after = [], set(), set()
    for comment in case["comments"]:
        shown = git(clone, "show", f"{case['start']}:{comment['path']}") or ""
        merged = git(clone, "show", f"{case['merge']}:{comment['path']}") or ""
        before |= {line.strip() for line in shown.splitlines()}
        after |= {line.strip() for line in merged.splitlines()}
        piece = around(shown, comment["line_text"], 60)
        pieces.append(f"## {comment['path']}\n```python\n{piece}\n```")
    prompt = (HERE.parent / "prompts" / "memory.md").read_text(encoding="utf-8")
    answer = run(
        prompt.format(
            project=case["repository"],
            title=case["title"],
            pieces="\n\n".join(dict.fromkeys(pieces)),
        ),
        Path("/work/empty"),
        os.environ["ARM_MODEL"],
        schema=SCHEMA,
    )
    given = answer["answer"]["structured_output"]
    lines = {part.strip(" +-") for line in given["lines"] for part in line.splitlines()}
    new = {line for line in after - before if len(line) > 10}
    result = {
        "case": case["key"],
        "after_training": case["after_training"],
        "remembers": given["remembers"],
        "lines_given": len(lines),
        "lines_right": len(lines & new),
        "dollars": answer["answer"]["total_cost_usd"],
    }
    target.write_text(json.dumps(result, indent=1), encoding="utf-8")
    return tuple(result.values())


def main() -> None:
    """Asks about every pull request once."""
    cases_file, clones, folder = map(Path, sys.argv[1:4])
    folder.mkdir(parents=True, exist_ok=True)
    cases = json.loads(cases_file.read_text(encoding="utf-8"))
    with ThreadPoolExecutor(2) as pool:
        for line in pool.map(lambda case: ask(case, clones, folder), cases):
            print(*line, flush=True)


if __name__ == "__main__":
    main()
