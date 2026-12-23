"""
Draws the pull requests: ``python draw_sample.py <directory of clones>``, with the
harmless-edits experiment's directory on the import path.
"""

from __future__ import annotations

import json
import random
import sys
from dataclasses import dataclass
from pathlib import Path

from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile

from draw import QUOTAS, ProjectDraw, Quota
from sample import DrawnPullRequest, Sample

SEED = 20261224
"""
The seed of every random choice of this draw.
"""

LARGE_QUOTA = 10
"""
How many pull requests the harmless-edits experiment drew from each of its two large
projects, which give no further one.
"""

ADDED_PROJECTS = (
    "pypa/pip",
    "psf/requests",
    "networkx/networkx",
    "sphinx-doc/sphinx",
    "tornadoweb/tornado",
)
"""
The projects the harmless-edits experiment did not draw from.
"""

DATA_DIRECTORY = Path(__file__).resolve().parent / "data"
"""
The directory holding everything the experiment records.
"""


@dataclass
class RemainingProjectDraw(ProjectDraw):
    """
    The draw from the pull requests of one project that are not taken already.
    """

    taken: frozenset[int] = frozenset()
    """
    The numbers of the pull requests drawn before.
    """

    def candidates(self) -> list[tuple[int, str]]:
        """
        :return: :meth:`ProjectDraw.candidates` without those :attr:`taken`.
        """
        return [
            (number, commit)
            for number, commit in super().candidates()
            if number not in self.taken
        ]


def drawn_from(
    projects: tuple[str, ...],
    clones: Path,
    purpose: str,
    taken: tuple[DrawnPullRequest, ...],
) -> tuple[tuple[DrawnPullRequest, ...], list[dict]]:
    """
    :param projects: The projects to draw one pull request from each.
    :param clones: The directory holding a clone of each.
    :param purpose: What the pull requests are for, part of the seed.
    :param taken: The pull requests drawn before.
    :return: The pull requests, and the record of each project's draw.
    """
    drawn: list[DrawnPullRequest] = []
    records: list[dict] = []
    for project in projects:
        quota = Quota(project, 1)
        draw = RemainingProjectDraw(
            quota,
            GitCommandRunner(clones / quota.clone_name),
            taken=frozenset(pull.number for pull in taken if pull.project == project),
        )
        record = draw.run(random.Random(f"{SEED}/{purpose}/{project}"))
        records.append(record.to_json())
        drawn += draw.drawn
    return tuple(drawn), records


def main() -> None:
    """
    Draw the measured and the development pull requests and record both.
    """
    clones = Path(sys.argv[1])
    reused = Sample.drawn().pull_requests
    every_project = (*(quota.project for quota in QUOTAS), *ADDED_PROJECTS)
    small_projects = tuple(
        project
        for project in every_project
        if sum(pull.project == project for pull in reused) < LARGE_QUOTA
    )
    added, added_records = drawn_from(small_projects, clones, "measured", reused)
    measured = (*reused, *added)
    development, development_records = drawn_from(
        every_project, clones, "development", measured
    )
    for name, pulls in (("sample", measured), ("development_sample", development)):
        TextFile(DATA_DIRECTORY / f"{name}.json").write(
            json.dumps(Sample(pulls).to_json(), indent=1) + "\n"
        )
    TextFile(DATA_DIRECTORY / "draw.json").write(
        json.dumps(
            {"measured": added_records, "development": development_records}, indent=1
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
