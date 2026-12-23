"""
Brings a branch up to date in a scratch clone, stepping across a rewrite of the default
branch.

Run from the repository's root::

    .venv/bin/python experiments/replay_rewrites/replay.py BRANCH SCRATCH_CLONE
"""

from __future__ import annotations

from pathlib import Path

from branch_update import OutdatedBranch
from cyclopts import run
from rewrites import KeywordOnlyRewrite

from basstler.git.commands import GitCommandRunner


def replay(
    branch: str,
    clone: Path,
    *,
    origin: str = "https://github.com/KAOS-public/basstler",
    default_branch: str = "main",
    merge_only: bool = False,
) -> None:
    """
    Update a branch and say what was stepped across and what is left for a person.

    :param branch: The branch, as the origin names it, or a full reference of it such as
        ``refs/pull/455/head``.
    :param clone: A directory of its own to work in, made when it is missing. The result
        is its branch ``refreshed``; nothing is pushed.
    :param origin: The repository both branches are fetched from.
    :param default_branch: The branch to come up to.
    :param merge_only: Merge without repeating the rewrite, to compare.
    """
    clone.mkdir(parents=True, exist_ok=True)
    git = GitCommandRunner(working_directory=clone)
    git.run("init", "--quiet")
    head, target = "refs/replay/head", "refs/replay/default"
    git.run(
        "fetch", "--quiet", origin, f"+{branch}:{head}", f"+{default_branch}:{target}"
    )
    update = OutdatedBranch(
        git=git,
        head=git.commit_at(reference=head),
        default_branch=git.commit_at(reference=target),
        rewrite=None if merge_only else KeywordOnlyRewrite(git=git),
    ).update()
    git.run("update-ref", "refs/heads/refreshed", update.reached)
    if update.crossed:
        title = git.run(
            "log", "-1", "--format=%s", update.crossed.merge.second_parent.object_hash
        )
        print(f"Stepped across: {title}")
        print(f"  repeated on {len(update.crossed.repeated_paths)} files of the branch")
        for place in update.crossed.undecided:
            print(f"  could not tell, look at it: {place}")
    if update.stopped_at is None:
        print(f"Up to date: branch refreshed in {clone.as_posix()}")
        return
    title = git.run("log", "-1", "--format=%h %cs %s", update.stopped_at)
    print(f"Stopped at: {title}")
    for path in sorted(update.left_paths):
        print(f"  left for you: {path.as_posix()}")
    print(
        f"Everything before it is in branch refreshed in {clone.as_posix()}. "
        f"There, merge {update.stopped_at[:12]}, resolve these files and push the result "
        "to a branch to run this again on."
    )


if __name__ == "__main__":
    run(replay)
