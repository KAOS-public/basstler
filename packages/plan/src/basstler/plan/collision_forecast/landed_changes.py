"""
What earlier work changed, read from the main branch.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePosixPath

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.locations import ProjectLocation
from basstler.plan.collision_forecast.repository_files import RepositoryFiles
from basstler.plan.collision_forecast.wording import WordRarity, Wording

RECORD_START = "\x02"
"""
What each commit's record is made to start with, which no message or path holds and which
does not count as white space.
"""

FIELD_END = "\x03"
"""
What each commit's message is made to end with, which no message or path holds.
"""

MOST_FILES_CHANGED = 60
"""
A change of more files than this moved or reformatted the repository, which says nothing
about which files belong together.
"""


@dataclass(frozen=True, kw_only=True)
class LandedChange:
    """
    One change the main branch took in.
    """

    message: str
    """
    Its commit message.
    """

    paths: frozenset[PurePosixPath]
    """
    The files it changed.
    """

    plan_identifier: str | None = None
    """
    The plan its branch belonged to, ``None`` when no plan names the branch.
    """

    @cached_property
    def wording(self) -> Wording:
        """
        What it is about: its message and the names of the files it changed.
        """
        return Wording(
            text="\n".join([self.message, *sorted({path.name for path in self.paths})])
        )


@dataclass(frozen=True, kw_only=True)
class LandedChanges:
    """
    The changes a commit of the main branch builds on, newest first.
    """

    changes: tuple[LandedChange, ...]
    """
    The changes, each naming its files as they are called at that commit.
    """

    @classmethod
    def before(
        cls,
        *,
        commit: str,
        files: RepositoryFiles,
        plans_by_branch: Mapping[str, str],
        git: GitCommandRunner,
    ) -> LandedChanges:
        """
        :param commit: A commit of the main branch.
        :param files: That commit's files.
        :param plans_by_branch: The plan each item's branch belongs to.
        :param git: The repository holding it.
        :return: Every change up to that commit.
        """
        records = git.run(
            "log",
            GitOption.FIRST_PARENT,
            GitOption.NAME_ONLY,
            f"{GitOption.FORMAT}={RECORD_START}%B{FIELD_END}",
            commit,
        ).split(RECORD_START)[1:]
        changes = []
        for record in records:
            message, _, listing = record.partition(FIELD_END)
            paths = {
                files.moved_to(path=PurePosixPath(line))
                for line in listing.splitlines()
                if line
            }
            if len(paths) > MOST_FILES_CHANGED:
                continue
            changes.append(
                LandedChange(
                    message=message.strip(),
                    paths=frozenset(path for path in paths if path is not None),
                    plan_identifier=next(
                        (
                            plans_by_branch[branch]
                            for branch in cls.branches_named_in(message=message)
                            if branch in plans_by_branch
                        ),
                        None,
                    ),
                )
            )
        return cls(changes=tuple(changes))

    @staticmethod
    def branches_named_in(*, message: str) -> list[str]:
        """
        :param message: A merge commit's message.
        :return: What it may name as the merged branch, with and without its owner.
        """
        head = message.partition("\n")[0].split()[-1:]
        return [name.partition("/")[2] for name in head]

    @staticmethod
    def plans_by_branch(*, notes_commit: str, git: GitCommandRunner) -> dict[str, str]:
        """
        :param notes_commit: A commit of the personal-notes branch.
        :param git: The repository holding it.
        :return: The plan each branch ever belonged to until then, landed ones included.
        """
        written = git.run(
            "log",
            GitOption.PATCH,
            GitOption.REVERSE,
            f"{GitOption.FORMAT}=",
            notes_commit,
            GitOption.END_OF_OPTIONS,
            ProjectLocation.PLAN_BRANCH_INDEX.as_posix(),
        )
        added = (
            line.removeprefix("+").split("\t")
            for line in written.splitlines()
            if line.startswith("+") and "\t" in line
        )
        return {branch: plan for branch, plan in added}

    # %% what the changes say about a file

    @cached_property
    def change_counts(self) -> Counter[PurePosixPath]:
        """
        How many of the changes touched each file.
        """
        return Counter(path for change in self.changes for path in change.paths)

    @cached_property
    def rarity(self) -> WordRarity:
        """
        How much each word says among the changes.
        """
        return WordRarity(tuple(change.wording for change in self.changes))

    def share_changing_each_file(
        self, *, changes: Mapping[int, float]
    ) -> dict[PurePosixPath, float]:
        """
        :param changes: How much each change counts, by its position.
        :return: The weighted share of them that touched each file.
        """
        total = sum(changes.values())
        shares: Counter[PurePosixPath] = Counter()
        for position, weight in changes.items():
            for path in self.changes[position].paths:
                shares[path] += weight / total
        return dict(shares)
