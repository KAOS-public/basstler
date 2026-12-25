"""Draws the pull requests the experiment is measured on, before any tool exists."""

from __future__ import annotations

import json
import random
import re
import subprocess
from pathlib import Path

# %% what is drawn from

USED_BEFORE = {
    int(number)
    for number in (
        "244 247 256 259 268 277 279 281 284 286 292 296 310 331 402 413 428 429 430 432"
    ).split()
}
"""Pull requests the claims-from-runs experiment measured; 498 to 560 were used by all."""

OLDEST, NEWEST = 350, 689
"""Older ones have another package layout; newer ones were not merged at the draw."""


def git(*arguments: str) -> str:
    """:return: What a git command prints."""
    return subprocess.run(
        ["git", *arguments], capture_output=True, encoding="utf-8", check=True
    ).stdout


def changes_code_and_tests(merge_commit: str) -> bool:
    """:return: Whether the merge changes Python source and a test file, in at most 200 files."""
    paths = git(
        "diff", "--no-renames", "--name-only", f"{merge_commit}^1", merge_commit
    ).splitlines()
    python = [path for path in paths if path.endswith(".py")]
    tests = [path for path in python if Path(path).name.startswith("test_")]
    source = [
        path for path in python if "tests/" not in path and "test_support/" not in path
    ]
    return bool(tests and source) and len(paths) <= 200


# %% the draw

merges = {}
for line in git(
    "log", "--first-parent", "--merges", "--format=%H %s", "91e7c74b5"
).splitlines():
    match = re.match(r"(\w{40}) Merge pull request #(\d+) ", line)
    if match and OLDEST <= int(match[2]) <= NEWEST:
        merges[int(match[2])] = match[1]
usable = {
    number: commit
    for number, commit in merges.items()
    if number not in USED_BEFORE
    and not 498 <= number <= 560
    and changes_code_and_tests(commit)
}
recent = sorted(number for number in usable if number > 560)
older = sorted(number for number in usable if number < 498)
drawn = random.Random(20261225).sample(older, min(16, len(older)))
order = recent + drawn
random.Random(20261225).shuffle(order)
document = {"older_pool": len(older), "recent": recent, "order": order}
document["merge_commits"] = {number: usable[number] for number in order}
Path(__file__).with_name("held-out.json").write_text(
    json.dumps(document, indent=1) + "\n", encoding="utf-8"
)
print(len(older), "older in the pool;", len(recent), "recent;", order)
