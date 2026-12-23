"""
Draws the sample: ``python draw.py <directory of clones>`` with the fixed seed.
"""

from __future__ import annotations

import json
import random
import sys
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path

from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange
from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

from sample import (
    DATA_DIRECTORY,
    SAMPLE_PATH,
    DrawnPullRequest,
    Sample,
    python_changed_lines,
)

# %% what is drawn

SEED = 20261223
"""
The seed of every random choice of the draw.
"""

WINDOW_START = "2024-12-15T00:00:00Z"
"""
The earliest moment a drawn pull request landed.
"""

WINDOW_END = "2026-12-15T00:00:00Z"
"""
The latest moment a drawn pull request landed.
"""

LARGEST_SIZE = 1500
"""
The most changed Python lines a drawn pull request has.
"""


@dataclass(frozen=True)
class Quota:
    """
    How many pull requests one project gives.
    """

    project: str
    """
    The project as ``owner/name``.
    """

    drawn: int = 2
    """
    How many of its pull requests are drawn.
    """

    @property
    def clone_name(self) -> str:
        """
        The name of the directory its clone is in.
        """
        return self.project.replace("/", "__")


QUOTAS = (
    Quota("KAOS-public/basstler", 10),
    Quota("cram2/cognitive_robot_abstract_machine", 10),
    Quota("psf/black"),
    Quota("pallets/flask"),
    Quota("encode/httpx"),
    Quota("pytest-dev/pytest"),
    Quota("python/mypy"),
    Quota("pydantic/pydantic"),
    Quota("aio-libs/aiohttp"),
    Quota("scrapy/scrapy"),
    Quota("celery/celery"),
    Quota("python-poetry/poetry"),
    Quota("Textualize/rich"),
    Quota("sqlfluff/sqlfluff"),
    Quota("scikit-learn/scikit-learn"),
    Quota("pandas-dev/pandas"),
    Quota("ansible/ansible"),
)
"""
The projects drawn from.
"""

READ_TWICE = {
    "KAOS-public/basstler": 4,
    "cram2/cognitive_robot_abstract_machine": 4,
}
"""
How many pull requests of the two large quotas are read twice.
"""

INDEPENDENT_READ_TWICE = 8
"""
How many pull requests of all other projects together are read twice.
"""


class Exclusion(StrEnum):
    """
    Why a pull request met in the draw is passed over.
    """

    BOT = "opened by a bot"
    """
    Its landed commit, or the commit it merges, has a bot as author.
    """

    NO_PYTHON = "changes no Python line"
    """
    It changes no line of a Python file.
    """

    EXTREME_SIZE = "changes too many Python lines"
    """
    It changes more than :data:`LARGEST_SIZE` lines of Python files.
    """


# %% landed pull requests


@dataclass(frozen=True)
class LandedCommit:
    """
    A commit on a default branch, read as the pull request it lands.
    """

    commit: str
    """
    The commit.
    """

    subject: str
    """
    The first line of its message.
    """

    @property
    def pull_request_number(self) -> int | None:
        """
        The number of the pull request GitHub's merge or squash message names, ``None``
        for a commit that lands none.
        """
        prefix = "Merge pull request #"
        if self.subject.startswith(prefix):
            number = self.subject.removeprefix(prefix).split()[0]
        elif self.subject.endswith(")") and "(#" in self.subject:
            number = self.subject.removesuffix(")").rpartition("(#")[2]
        else:
            return None
        return int(number) if number.isdigit() else None


# %% drawing


class ProjectDrawRecord(ValidatedJSONModel):
    """
    What the draw from one project did.
    """

    project: str
    """
    The project as ``owner/name``.
    """

    candidate_count: int
    """
    How many pull requests landed in the window.
    """

    drawn: tuple[int, ...]
    """
    The numbers of the pull requests taken.
    """

    excluded: dict[int, Exclusion]
    """
    The pull requests passed over before the quota was full, and why.
    """


@dataclass
class ProjectDraw:
    """
    The draw from one project, walking its candidates in random order.
    """

    quota: Quota
    """
    The project and how many pull requests it gives.
    """

    git: GitCommandRunner
    """
    The project's clone.
    """

    drawn: list[DrawnPullRequest] = field(default_factory=list)
    """
    The pull requests taken so far.
    """

    excluded: dict[int, Exclusion] = field(default_factory=dict)
    """
    The pull requests passed over so far, and why.
    """

    def candidates(self) -> list[tuple[int, str]]:
        """
        :return: The number and landed commit of every pull request that landed in the
            window, in ascending order.
        """
        listing = self.git.run(
            "log",
            "--first-parent",
            f"--since={WINDOW_START}",
            f"--until={WINDOW_END}",
            "--format=%H%x1f%s",
        )
        landed = [LandedCommit(*line.split("\x1f", 1)) for line in listing.splitlines()]
        return sorted(
            (commit.pull_request_number, commit.commit)
            for commit in landed
            if commit.pull_request_number is not None
        )

    def exclusion(self, drawn: DrawnPullRequest) -> Exclusion | None:
        """
        :param drawn: A pull request met in the draw.
        :return: Why it is passed over, ``None`` when it is taken.
        """
        authors = [
            self.git.run("show", "--no-patch", "--format=%an", commit).lower()
            for commit in (
                drawn.landed_commit,
                *self.git.parents_of(drawn.landed_commit)[1:],
            )
        ]
        if any("[bot]" in name or name.endswith((" bot", "-bot")) for name in authors):
            return Exclusion.BOT
        size = python_changed_lines(
            CommitRange(self.git, drawn.base_commit, drawn.landed_commit).file_changes()
        )
        if size == 0:
            return Exclusion.NO_PYTHON
        if size > LARGEST_SIZE:
            return Exclusion.EXTREME_SIZE
        return None

    def run(self, randomness: random.Random) -> ProjectDrawRecord:
        """
        Take pull requests in random order until the quota is full.

        :param randomness: The source of the random order.
        :return: What the draw did.
        """
        candidates = self.candidates()
        order = randomness.sample(candidates, len(candidates))
        for number, commit in order:
            if len(self.drawn) == self.quota.drawn:
                break
            candidate = DrawnPullRequest(
                self.quota.project,
                number,
                self.git.commit_at(f"{commit}^1"),
                commit,
                is_read_twice=False,
            )
            reason = self.exclusion(candidate)
            if reason is None:
                self.drawn.append(candidate)
            else:
                self.excluded[number] = reason
        return ProjectDrawRecord(
            self.quota.project,
            len(candidates),
            tuple(drawn.number for drawn in self.drawn),
            self.excluded,
        )


def chosen_for_second_reader(
    drawn: list[DrawnPullRequest], randomness: random.Random
) -> set[str]:
    """
    :param drawn: The whole sample.
    :param randomness: The source of the random choice.
    :return: The identifiers of the pull requests two readers mark.
    """
    chosen: set[str] = set()
    for project, count in READ_TWICE.items():
        own = [pull.identifier for pull in drawn if pull.project == project]
        chosen.update(randomness.sample(own, count))
    independent = [pull.identifier for pull in drawn if pull.project not in READ_TWICE]
    chosen.update(randomness.sample(independent, INDEPENDENT_READ_TWICE))
    return chosen


def main() -> None:
    """
    Draw the sample and record it with every exclusion.
    """
    clones = Path(sys.argv[1])
    drawn: list[DrawnPullRequest] = []
    records: list[ProjectDrawRecord] = []
    for quota in QUOTAS:
        draw = ProjectDraw(quota, GitCommandRunner(clones / quota.clone_name))
        records.append(draw.run(random.Random(f"{SEED}/{quota.project}")))
        drawn += draw.drawn
        print(records[-1])
    read_twice = chosen_for_second_reader(drawn, random.Random(SEED))
    sample = Sample(
        tuple(
            replace(pull, is_read_twice=pull.identifier in read_twice) for pull in drawn
        )
    )
    TextFile(SAMPLE_PATH).write(json.dumps(sample.to_json(), indent=1) + "\n")
    TextFile(DATA_DIRECTORY / "draw.json").write(
        json.dumps([record.to_json() for record in records], indent=1) + "\n"
    )


if __name__ == "__main__":
    main()
