"""
Show that a silent run is not a blind one: ``planted.py <results.jsonl> <work
directory>`` adds four lines that break a checked rule to a changed file of eight fresh
pull requests, drawn with seed 561, and runs both forms again.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

from replay import form_a, form_b, run, with_git_option, worktree

PLANTED = Path(__file__).with_name("planted_code.py")
"""
The code added, whose four violations are marked.
"""

if __name__ == "__main__":
    results, work = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    checkout = work / "checkout"
    fresh = PLANTED.parents[1] / "data" / "fresh.txt"
    lines = fresh.read_text(encoding="utf-8").split()
    for line in random.Random(561).sample(lines, 8):
        number, base, head = line.split(":")
        worktree(directory=checkout, commit=head)
        changed = run(
            *("git", "diff", "--name-only", "--diff-filter=M", base, head),
            *("--", "*.py", ":!test_support/basstler_testing/dataset"),
            directory=checkout,
        ).split()
        base = with_git_option(directory=checkout, commit=base, parents=[base])
        head = with_git_option(directory=checkout, commit=head, parents=[base])
        run("git", "checkout", "--quiet", "--force", head, directory=checkout)
        path = checkout / changed[0]
        text = path.read_text(encoding="utf-8")
        planted = PLANTED.read_text(encoding="utf-8").partition("# %% planted\n")[2]
        path.write_text(text + planted, encoding="utf-8")
        run("git", "commit", "-qam", "Plant", directory=checkout)
        head = run(
            *("git", "commit-tree", "HEAD^{tree}", "-p", base, "-m", "Plant"),
            directory=checkout,
        ).strip()
        run("git", "checkout", "--quiet", "--force", head, directory=checkout)
        record = {
            "pull_request": int(number),
            "path": changed[0],
            "first_planted_line": len(text.splitlines()) + 1,
            "A": form_a(checkout=checkout, work=work),
            "B": form_b(checkout=checkout, work=work, base=base, head=head),
        }
        with results.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record) + "\n")
        print(
            number,
            changed[0],
            *(f"{form}: {len(record[form]['reports'])}" for form in "AB"),
            flush=True,
        )
