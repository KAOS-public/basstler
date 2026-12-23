"""
Updates every pull request of the sample that conflicts, and records how far each came.

Run from the repository's root, in a clone holding the sample's heads::

    .venv/bin/python experiments/replay_rewrites/measure.py CLONE RESULTS [NUMBER ...]
"""

from __future__ import annotations

import csv
from pathlib import Path

from branch_update import OutdatedBranch
from cyclopts import run
from rewrites import KeywordOnlyRewrite

from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile

SAMPLE = Path(__file__).parent / "data" / "open_pull_requests.tsv"
"""
The pull requests of the sample.
"""


def sample_heads() -> dict[int, str]:
    """
    :return: The head of each pull request of the sample, by its number.
    """
    rows = csv.DictReader(TextFile(path=SAMPLE).read().splitlines(), delimiter="\t")
    return {int(row["number"]): row["head"] for row in rows}


def measure(
    clone: Path,
    results: Path,
    *numbers: int,
    default_branch: str = "14d07201b",
    merge_only: bool = False,
) -> None:
    """
    Append a row for each pull request: its number, the commit it stopped at, the files
    left there, whether it crossed the rewrite, the places left undecided and the last
    clean commit.

    :param clone: The clone.
    :param results: The table to append to.
    :param numbers: The pull requests.
    :param default_branch: The commit to come up to.
    :param merge_only: Only merge, commit by commit, to measure the merge driver git is
        set up with.
    """
    git = GitCommandRunner(working_directory=clone)
    rewrite = KeywordOnlyRewrite(git=git)
    heads = sample_heads()
    for number in numbers:
        update = OutdatedBranch(
            git=git,
            head=heads[number],
            default_branch=git.commit_at(reference=default_branch),
            rewrite=None if merge_only else rewrite,
        ).update()
        crossed = update.crossed
        with results.open("a", encoding="utf-8") as table:
            csv.writer(table, delimiter="\t", lineterminator="\n").writerow(
                (
                    number,
                    (update.stopped_at or "")[:12],
                    " ".join(sorted(path.as_posix() for path in update.left_paths)),
                    bool(crossed) and not crossed.merge.conflicted_paths,
                    len(crossed.undecided) if crossed else 0,
                    update.reached,
                )
            )
        print(
            number,
            update.stopped_at,
            [p.as_posix() for p in update.left_paths],
            crossed and crossed.undecided,
            flush=True,
        )


if __name__ == "__main__":
    run(measure)
