"""
What the commits of the default branch cost the open pull requests, and what repeating a
rewrite spares them, read from the measured tables.

Run from the repository's root to print every number the report gives::

    .venv/bin/python experiments/replay_rewrites/cost.py
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from cyclopts import run

from basstler.text_file import TextFile

DATA = Path(__file__).parent / "data"
"""
The measured tables.
"""

REWRITE_SIZE = 100
"""
The fewest files a commit of the default branch changes to count as a rewrite, as the
hypothesis says.
"""

HANDLED_ELSEWHERE = frozenset({454, 477, 480, 486, 500, 543})
"""
The pull requests the hypothesis counts among those that conflict and nowhere else.
"""


def table(*, name: str) -> list[dict[str, str]]:
    """
    :param name: A measured table's file name.
    :return: Its rows, by column.
    """
    lines = TextFile(path=DATA / name).read().splitlines()
    return list(csv.DictReader(lines, delimiter="\t"))


# %% the default branch


@dataclass(frozen=True, kw_only=True)
class DefaultBranchCommit:
    """
    One commit of the default branch and the conflicts it brought.
    """

    pull_request_number: int
    """
    The pull request it merged.
    """

    title: str
    """
    That pull request's title.
    """

    changed_files: int
    """
    How many files it changed.
    """

    stopped: frozenset[int]
    """
    The open pull requests that merged cleanly before it and conflict since.
    """

    worsened: frozenset[int]
    """
    The open pull requests with more conflicting files after it than before.
    """

    conflicting_files: int
    """
    The files that began to conflict with it, over all pull requests.
    """

    @property
    def is_rewrite(self) -> bool:
        """
        Whether it is one, by the hypothesis's measure.
        """
        return self.changed_files >= REWRITE_SIZE


# %% the open pull requests


@dataclass(frozen=True, kw_only=True)
class SparedPullRequest:
    """
    The files of one pull request that conflict around the rewrite.
    """

    number: int
    """
    The pull request.
    """

    title: str
    """
    Its title.
    """

    before: int
    """
    The files conflicting just before the rewrite.
    """

    merged: int
    """
    The files conflicting just after it.
    """

    repeated: int
    """
    The files conflicting just after it when it is repeated on the branch.
    """

    @property
    def anyway(self) -> int:
        """
        The conflicting files the rewrite has no part in.
        """
        return min(self.before, self.repeated)

    @property
    def left(self) -> int:
        """
        The files still conflicting because of the rewrite once it is repeated.
        """
        return self.repeated - self.anyway

    @property
    def spared(self) -> int:
        """
        The files repeating it takes off a person.
        """
        return max(self.merged - self.repeated, 0)


# %% the whole


@dataclass(frozen=True, kw_only=True)
class RewriteCost:
    """
    The measured tables, read together.
    """

    @cached_property
    def commits(self) -> tuple[DefaultBranchCommit, ...]:
        """
        Every commit of the default branch the open work was behind, the one that made
        most files conflict first.
        """
        stopped, worsened = defaultdict(set), defaultdict(set)
        files, seen = Counter(), set()
        for row in table(name="conflicts.tsv"):
            number = int(row["number"])
            if not int(row["newly_conflicting"]):
                continue
            if number not in seen:
                stopped[row["commit"]].add(number)
                seen.add(number)
            worsened[row["commit"]].add(number)
            files[row["commit"]] += int(row["newly_conflicting"])
        return tuple(
            sorted(
                (
                    DefaultBranchCommit(
                        pull_request_number=int(row["pull_request"] or 0),
                        title=row["title"],
                        changed_files=int(row["changed_files"]),
                        stopped=frozenset(stopped[row["commit"][:12]]),
                        worsened=frozenset(worsened[row["commit"][:12]]),
                        conflicting_files=files[row["commit"][:12]],
                    )
                    for row in table(name="main_commits.tsv")
                ),
                key=lambda commit: -commit.conflicting_files,
            )
        )

    @property
    def costliest(self) -> tuple[DefaultBranchCommit, ...]:
        """
        The commits that made most files conflict, and every other rewrite.
        """
        return self.commits[:8] + tuple(
            commit for commit in self.commits[8:] if commit.is_rewrite
        )

    @cached_property
    def conflicting(self) -> frozenset[int]:
        """
        The pull requests that conflict with the default branch.
        """
        return frozenset(int(row["number"]) for row in table(name="conflicts.tsv"))

    @cached_property
    def spared(self) -> tuple[SparedPullRequest, ...]:
        """
        Every pull request the rewrite made conflict in more files, the most spared one
        first.
        """
        titles = {int(row["number"]): row["title"] for row in table(name="titles.tsv")}
        measured = (
            SparedPullRequest(
                number=int(row["number"]),
                title=titles[int(row["number"])],
                before=int(row["before"]),
                merged=int(row["merged"]),
                repeated=int(row["repeated"]),
            )
            for row in table(name="files_left.tsv")
        )
        return tuple(
            sorted(
                (each for each in measured if each.merged > each.before),
                key=lambda each: (-each.spared, each.number),
            )
        )

    @cached_property
    def worsened_with_mergiraf(self) -> tuple[int, int]:
        """
        How many of :attr:`spared` conflict in more files after the rewrite when
        mergiraf merges, and how many more files that is.
        """
        numbers = {each.number for each in self.spared}
        added = [
            int(row["merged"]) - int(row["before"])
            for row in table(name="mergiraf_files_left.tsv")
            if int(row["number"]) in numbers
        ]
        return sum(count > 0 for count in added), sum(added)

    @cached_property
    def finished(self) -> dict[str, frozenset[int]]:
        """
        The pull requests that end without a conflict, by the way of merging.
        """
        found = defaultdict(set)
        for row in table(name="rivals.tsv"):
            is_finished = (
                not row["stopped_at"]
                if row["way"].startswith("small steps")
                else row["conflicting"] == "0"
            )
            if is_finished:
                found[f"{row['rival']}, {row['way']}"].add(int(row["number"]))
        for row in table(name="replays.tsv"):
            if not row["stopped_at"]:
                found[f"{row['version']} replay, {row['driver']}"].add(
                    int(row["number"])
                )
        return {
            way: frozenset(numbers - HANDLED_ELSEWHERE)
            for way, numbers in found.items()
        }

    @cached_property
    def failing(self) -> dict[str, tuple[str, ...]]:
        """
        The tests each result fails that the default branch passes, by the result's
        name.
        """
        rows = table(name="tests.tsv")
        expected = {
            test
            for row in rows
            if row["result"] == "main"
            for test in row["failing"].split()
        }
        found = defaultdict(list)
        for row in rows:
            found[row["result"]] += [
                test for test in row["failing"].split() if test not in expected
            ]
        return {name: tuple(tests) for name, tests in found.items()}


def report() -> None:
    """
    Print every number the report gives.
    """
    cost = RewriteCost()
    print(f"{len(cost.conflicting)} pull requests conflict")
    for commit in cost.commits:
        if commit.stopped or commit.is_rewrite or commit in cost.commits[:10]:
            print(
                f"#{commit.pull_request_number} {commit.changed_files} files changed: "
                f"stopped {len(commit.stopped)}, worsened {len(commit.worsened)}, "
                f"{commit.conflicting_files} files conflict: {commit.title}"
            )
    spared = cost.spared
    print(
        f"{len(spared)} pull requests worsened by the rewrite: "
        f"{sum(each.merged - each.before for each in spared)} more files, "
        f"{sum(each.repeated - each.before for each in spared)} with it repeated, "
        f"{sum(each.left == 0 for each in spared)} pull requests with none left"
    )
    worse, files = cost.worsened_with_mergiraf
    print(f"with mergiraf instead: {files} more files in {worse} pull requests")
    for way, numbers in cost.finished.items():
        print(f"{way}: {len(numbers)} {sorted(numbers)}")
    for name, tests in cost.failing.items():
        print(f"{name}: {len(tests)} tests fail that pass on main")


if __name__ == "__main__":
    run(report)
