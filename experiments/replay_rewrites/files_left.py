"""
Counts, for pull requests that lack the rewrite, the files that conflict just before it,
just after it, and just after it with the rewrite repeated on the branch.

Run from the repository's root, in a clone holding the sample's heads::

    .venv/bin/python experiments/replay_rewrites/files_left.py CLONE RESULTS [NUMBER ...]
"""

from __future__ import annotations

import csv
from pathlib import Path

from branch_update import OutdatedBranch
from cyclopts import run
from measure import SAMPLE
from rewrites import KeywordOnlyRewrite

from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile


def files_left(clone: Path, results: Path, *numbers: int) -> None:
    """
    Append a row for each pull request: its number and the three counts.

    :param clone: The clone.
    :param results: The table to append to.
    :param numbers: The pull requests.
    """
    git = GitCommandRunner(working_directory=clone)
    rewrite = KeywordOnlyRewrite(git=git)
    rows = csv.DictReader(TextFile(path=SAMPLE).read().splitlines(), delimiter="\t")
    heads = {int(row["number"]): row["head"] for row in rows}
    for number in numbers:
        head = heads[number]
        branch = OutdatedBranch(
            git=git, head=head, default_branch=rewrite.commit, rewrite=rewrite
        )
        if not branch.lacks_rewrite:
            continue
        conflicts = [
            len(merge.conflicted_paths)
            for merge in (
                branch.merge(head=head, target=branch.rewrite_parent),
                branch.merge(head=head, target=rewrite.commit),
                branch.cross(head=head).merge,
            )
        ]
        with results.open("a", encoding="utf-8") as table:
            print(number, *conflicts, sep="\t", file=table)


if __name__ == "__main__":
    run(files_left)
