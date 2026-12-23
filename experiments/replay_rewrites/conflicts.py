"""
Finds the commits of the default branch each pull request began to conflict with.

Run from the repository's root, in a clone holding the sample's heads::

    .venv/bin/python experiments/replay_rewrites/conflicts.py CLONE RESULTS NUMBER ...
"""

from __future__ import annotations

from pathlib import Path

from branch_update import OutdatedBranch
from cyclopts import run
from measure import sample_heads

from basstler.git.commands import GitCommandRunner


def conflicts(
    clone: Path, results: Path, *numbers: int, default_branch: str = "14d07201b"
) -> None:
    """
    Append a row for each commit of the default branch that changes which files of a pull
    request conflict: the pull request, the commit, the files that began to conflict and
    all that do.

    :param clone: The clone.
    :param results: The table to append to.
    :param numbers: The pull requests.
    :param default_branch: The commit to come up to.
    """
    git = GitCommandRunner(working_directory=clone)
    for number in numbers:
        head = sample_heads()[number]
        branch = OutdatedBranch(
            git=git, head=head, default_branch=default_branch, rewrite=None
        )
        known = frozenset()
        for commit in branch.missing_commits(start=head, target=default_branch):
            paths = branch.merge(head=head, target=commit).conflicted_paths
            if paths != known:
                row = (number, commit[:12], len(paths - known), len(paths))
                with results.open("a", encoding="utf-8") as table:
                    print(*row, sep="\t", file=table)
            known = paths


if __name__ == "__main__":
    run(conflicts)
