"""
Records which pull requests of basstler collided, and what was written about each before
it started: ``python -m experiments.collision_forecast.record_history <clone>``.

The clone needs the full history of ``main`` and ``claude/personal-notes``, and every
pull request's head fetched as ``refs/experiment/pull/<number>``.
"""

from __future__ import annotations

import ast
import csv
import json
import sys
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from functools import cached_property
from itertools import combinations
from pathlib import Path, PurePosixPath
from typing import Annotated

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner, GitMergeTreeExitCode
from basstler.json_model import ValidatedJSONModel
from basstler.locations import ProjectLocation
from basstler.plan.model import PlanDocument, PlanItem, PlanManifest
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile
from pydantic import BeforeValidator
from experiments.collision_forecast.recorded import (
    ConcurrentPair,
    ForecastPullRequest,
    ItemBeforeStart,
    RecordedFile,
    RecordedHistory,
)

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
What this script prints through.
"""


class RecordedReference(StrEnum):
    """
    The branches the history is read from.
    """

    MAIN = "origin/main"
    """
    The default branch.
    """

    NOTES = "origin/claude/personal-notes"
    """
    The branch the plans are kept on.
    """

    PULL_REQUESTS = "refs/experiment/pull"
    """
    The directory of references holding one pull request's head each.
    """


class BasstlerAddress(StrEnum):
    """
    The addresses basstler's repository has had, whose pull requests kept their numbers.
    """

    PERSONAL = "AbdelrhmanBassiouny/basstler"
    """
    The first one.
    """

    ORGANIZATION = "KAOS-repositories/basstler"
    """
    The one after it.
    """

    PUBLIC = "KAOS-public/basstler"
    """
    The present one.
    """


SAMPLE_DIRECTORY = "dataset"
"""
The directories of test samples, some of which hold code that does not parse.
"""

COMMIT_DATE_MARK = "written "
"""
What the line dating a commit starts with, which no path of the repository does.
"""

# %% pull requests


class ListedPullRequest(ValidatedJSONModel):
    """
    A pull request as GitHub listed it.
    """

    number: int
    """
    Its number.
    """

    created: datetime
    """
    When it was opened.
    """

    merged: Annotated[datetime | None, BeforeValidator(lambda text: text or None)]
    """
    When it was merged.
    """

    closed: Annotated[datetime | None, BeforeValidator(lambda text: text or None)]
    """
    When it was closed, by merging or without.
    """

    branch: str
    """
    The branch it is opened from.
    """

    head: str
    """
    The last commit of its branch.
    """

    base: str
    """
    The branch it is opened onto.
    """

    @classmethod
    def read_all(cls, *, path: Path) -> list[ListedPullRequest]:
        """
        :param path: The tab separated list.
        :return: Every pull request in it.
        """
        columns = (
            "number state draft created merged closed branch head base title".split()
        )
        return [
            cls.from_json(data=row)
            for row in csv.DictReader(
                TextFile(path=path).read().splitlines(),
                fieldnames=columns,
                delimiter="\t",
                quoting=csv.QUOTE_NONE,
            )
        ]


@dataclass(frozen=True)
class Work:
    """
    One pull request's own commits, told apart from what it was built on.
    """

    git: GitCommandRunner
    """
    The clone.
    """

    listed: ListedPullRequest
    """
    The pull request.
    """

    foundations: tuple[str, ...]
    """
    The commits whose history is not its own: what it was merged onto, or while it is
    not merged the main branch and the head of the branch it is opened onto.
    """

    recorded_at: datetime
    """
    When the history is recorded.
    """

    @cached_property
    def commits(self) -> tuple[str, ...]:
        """
        Its own commits, newest first, merges included.
        """
        return tuple(
            self.git.run(
                "rev-list",
                "--topo-order",
                self.listed.head,
                *(f"^{foundation}" for foundation in self.foundations),
            ).split()
        )

    @cached_property
    def start(self) -> datetime:
        """
        When its first own commit was written, or it was opened if that is earlier.
        """
        written = self.git.run(
            "log",
            GitOption.NO_MERGES,
            "--format=%aI",
            self.listed.head,
            *(f"^{foundation}" for foundation in self.foundations),
        ).split()
        return min(
            [self.listed.created, *(datetime.fromisoformat(date) for date in written)]
        ).astimezone(UTC)

    @cached_property
    def end(self) -> datetime:
        """
        When it was merged or closed, else when the history is recorded.
        """
        return self.listed.closed or self.recorded_at

    @cached_property
    def fork_point(self) -> str:
        """
        The commit its own changes are measured from.
        """
        return self.fork_point_of(commit=self.listed.head)

    def fork_point_of(self, *, commit: str) -> str:
        """
        :param commit: One of its own commits.
        :return: The commit its own changes until then are measured from.
        """
        return self.git.merge_base(first=self.foundations[-1], second=commit)

    @cached_property
    def changed_paths(self) -> frozenset[str]:
        """
        The files its own commits change in the end, moved files under both names.
        """
        return frozenset(
            self.git.run(
                "-c",
                "core.quotePath=false",
                "diff",
                GitOption.NAME_ONLY,
                "--no-renames",
                self.fork_point,
                self.listed.head,
            ).splitlines()
        )

    @cached_property
    def paths_by_commit_date(self) -> dict[datetime, set[str]]:
        """
        The files its own commits change, by when each commit was written.
        """
        paths: defaultdict[datetime, set[str]] = defaultdict(set)
        written_at = self.start
        for line in self.git.run(
            "-c",
            "core.quotePath=false",
            "log",
            GitOption.NO_MERGES,
            "--no-renames",
            GitOption.NAME_ONLY,
            f"--format={COMMIT_DATE_MARK}%aI",
            self.listed.head,
            *(f"^{foundation}" for foundation in self.foundations),
        ).splitlines():
            if line.startswith(COMMIT_DATE_MARK):
                written_at = datetime.fromisoformat(line.removeprefix(COMMIT_DATE_MARK))
            elif line:
                paths[written_at].add(line)
        return paths

    def paths_changed_before(self, *, moment: datetime) -> set[str]:
        """
        :param moment: When other work started.
        :return: The files its commits written until then change.
        """
        return {
            path
            for written_at, paths in self.paths_by_commit_date.items()
            if written_at < moment
            for path in paths
        }

    @cached_property
    def changed_definitions(self) -> frozenset[str]:
        """
        The functions, methods and class bodies it changes, as ``path::name``.
        """
        return frozenset(
            f"{path}::{name}"
            for path in self.changed_paths
            if path.endswith(".py")
            and SAMPLE_DIRECTORY not in PurePosixPath(path).parts
            for name in self.names_changed_in(path=path)
        )

    def names_changed_in(self, *, path: str) -> set[str]:
        """
        :param path: A Python file it changes.
        :return: The dotted names of the definitions whose own code differs.
        """
        before, after = (
            DefinitionBodies.of_module(
                source=self.git.file_at(commit=commit, path=path) or ""
            )
            for commit in (self.fork_point, self.listed.head)
        )
        return {
            name
            for name in before.keys() | after.keys()
            if before.get(name) != after.get(name)
        }

    def is_built_on(self, *, other: Work) -> bool:
        """
        :param other: A pull request that started earlier.
        :return: Whether this one started from the other's commits or holds them.
        """
        if not self.commits:
            return True
        others = set(other.commits)
        if others & set(self.commits):
            return True
        first = self.commits[-1]
        return any(
            self.git.contains(candidate=commit, descendant=first)
            for commit in other.commits[-1:]
        )

    def newest_commit_without(self, *, other: Work) -> str | None:
        """
        :param other: A pull request this one ran beside.
        :return: This one's newest own commit that had not yet taken in the other's
            head; ``None`` when a rebase left none.
        """
        head = other.listed.head
        if not self.git.contains(candidate=head, descendant=self.listed.head):
            return self.listed.head
        first_parents = self.git.run(
            "rev-list",
            GitOption.FIRST_PARENT,
            self.listed.head,
            *(f"^{foundation}" for foundation in self.foundations),
        ).split()
        return next(
            (
                commit
                for commit in first_parents
                if not self.git.contains(candidate=head, descendant=commit)
            ),
            None,
        )


class DefinitionBodies(dict[str, str]):
    """
    Each definition of a module by dotted name, with its code without the definitions
    nested in it.
    """

    @classmethod
    def of_module(cls, *, source: str) -> DefinitionBodies:
        """
        :param source: The module's text.
        :return: Its definitions.
        """
        bodies = cls()
        bodies.add_from(node=ast.parse(source), prefix="")
        return bodies

    def add_from(self, *, node: ast.AST, prefix: str) -> None:
        """
        :param node: The module or definition whose nested definitions are added.
        :param prefix: What their dotted names begin with.
        """
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
                name = f"{prefix}{child.name}"
                self.add_from(node=child, prefix=f"{name}.")
                child.body = [
                    statement
                    for statement in child.body
                    if not isinstance(
                        statement,
                        ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef,
                    )
                ]
                self[name] = ast.dump(child)


# %% plans


@dataclass(frozen=True, kw_only=True)
class PlanVersion:
    """
    A plan as one commit of the notes branch left it.
    """

    commit: str
    """
    The commit.
    """

    committed_at: datetime
    """
    When it was committed.
    """

    manifest: PlanManifest | None
    """
    The plan, ``None`` when the commit removed it.
    """


@dataclass(frozen=True, kw_only=True)
class ItemAddress:
    """
    A plan item, whatever is written in it.
    """

    plan_identifier: str
    """
    The directory of its plan.
    """

    item_identifier: str
    """
    Its id within the plan.
    """


@dataclass(frozen=True)
class NotesHistory:
    """
    Every version of every plan on the notes branch.
    """

    git: GitCommandRunner
    """
    The clone.
    """

    @cached_property
    def versions_by_plan(self) -> dict[str, list[PlanVersion]]:
        """
        Each plan's versions, oldest first.
        """
        versions = defaultdict(list)
        commit, committed_at = "", datetime.now(tz=UTC)
        plans = f"{ProjectLocation.PLANS.as_posix()}/*/{PlanDocument.MANIFEST}"
        for line in self.git.run(
            "log",
            GitOption.REVERSE,
            "--no-renames",
            "--raw",
            "--no-abbrev",
            "--format=%H %cI",
            RecordedReference.NOTES,
            GitOption.END_OF_OPTIONS,
            plans,
        ).splitlines():
            if not line:
                continue
            if not line.startswith(":"):
                commit, date = line.split()
                committed_at = datetime.fromisoformat(date)
                continue
            description, path = line.split("\t")
            blob, change = description.split()[-2:]
            versions[PurePosixPath(path).parent.name].append(
                PlanVersion(
                    commit=commit,
                    committed_at=committed_at,
                    manifest=None
                    if change == "D"
                    else PlanManifest.from_yaml(
                        text=self.git.run("cat-file", "blob", blob)
                    ),
                )
            )
        return versions

    def items_of(self, *, manifest: PlanManifest) -> Iterator[PlanItem]:
        """
        :param manifest: A version of a plan.
        :return: Its items whose pull request is on basstler.
        """
        for item in manifest.items:
            repository = manifest.repository_of(item=item).full_name
            if repository in set(BasstlerAddress):
                yield item

    @cached_property
    def addresses_by_pull_request(self) -> dict[int | str, set[ItemAddress]]:
        """
        The items each pull request was ever recorded for, by its number and by its
        branch.
        """
        addresses = defaultdict(set)
        for plan_identifier, versions in self.versions_by_plan.items():
            for version in versions:
                if version.manifest is None:
                    continue
                for item in self.items_of(manifest=version.manifest):
                    address = ItemAddress(
                        plan_identifier=plan_identifier,
                        item_identifier=item.identifier,
                    )
                    key = item.pull_request_number or item.branch
                    if key:
                        addresses[key].add(address)
        return addresses

    def item_before(
        self, *, address: ItemAddress, moment: datetime
    ) -> ItemBeforeStart | None:
        """
        :param address: An item.
        :param moment: When its work started.
        :return: What the last commit before that said of it, ``None`` when it was not
            written down yet.
        """
        earlier = [
            version
            for version in self.versions_by_plan[address.plan_identifier]
            if version.committed_at < moment
        ]
        if not earlier or earlier[-1].manifest is None:
            return None
        return next(
            (
                ItemBeforeStart(
                    notes_commit=earlier[-1].commit,
                    plan_identifier=address.plan_identifier,
                    item_identifier=address.item_identifier,
                    title=str(item.content["title"]),
                    notes=item.notes,
                )
                for item in earlier[-1].manifest.items
                if item.identifier == address.item_identifier
            ),
            None,
        )

    def item_before_work(self, *, work: Work) -> ItemBeforeStart | None:
        """
        :param work: A pull request's work.
        :return: The item it was for as written before it started, if there was one.
        """
        addresses = (
            self.addresses_by_pull_request.get(work.listed.number)
            or self.addresses_by_pull_request.get(work.listed.branch)
            or set()
        )
        described = (
            self.item_before(address=address, moment=work.start)
            for address in sorted(
                addresses,
                key=lambda address: (address.plan_identifier, address.item_identifier),
            )
        )
        return next((item for item in described if item is not None), None)


# %% recording


@dataclass(frozen=True)
class HistoryRecorder:
    """
    Reads the pull requests, their items and their collisions out of a clone.
    """

    git: GitCommandRunner
    """
    The clone.
    """

    listed: list[ListedPullRequest]
    """
    The repository's pull requests.
    """

    recorded_at: datetime
    """
    When the history is recorded.
    """

    @cached_property
    def merged_onto(self) -> dict[str, str]:
        """
        The commit each merged head was merged onto, by that head.
        """
        return {
            parents[1]: parents[0]
            for line in self.git.run(
                "log",
                "--merges",
                GitOption.REVERSE,
                "--format=%P",
                f"--glob={RecordedReference.PULL_REQUESTS}/*",
                RecordedReference.MAIN,
            ).splitlines()
            if len(parents := line.split()) == 2
        }

    def work_of(self, *, listed: ListedPullRequest) -> Work:
        """
        :param listed: A pull request.
        :return: Its own work.
        """
        heads_by_branch = {other.branch: other.head for other in self.listed}
        onto = self.merged_onto.get(listed.head) if listed.merged else None
        base_head = heads_by_branch.get(listed.base)
        return Work(
            git=self.git,
            listed=listed,
            foundations=(onto,)
            if onto
            else (RecordedReference.MAIN, *((base_head,) if base_head else ())),
            recorded_at=self.recorded_at,
        )

    def main_before(self, *, moment: datetime) -> str:
        """
        :param moment: When a piece of work started.
        :return: The last commit of the main branch before it.
        """
        return self.git.run(
            "rev-list",
            GitOption.ONE_COMMIT,
            GitOption.FIRST_PARENT,
            f"--before={int(moment.timestamp()) - 1}",
            RecordedReference.MAIN,
        )

    def pair_of(self, *, earlier: Work, later: Work) -> ConcurrentPair:
        """
        :param earlier: The work that started first.
        :param later: Work that started while it ran.
        :return: Whether the two collided.
        """
        commits = (
            earlier.newest_commit_without(other=later),
            later.newest_commit_without(other=earlier),
        )
        conflicting = (
            None
            if None in commits
            else self.conflicting_paths(first=commits[0], second=commits[1])
        )
        both_changed = {PurePosixPath(path).name for path in earlier.changed_paths} & {
            PurePosixPath(path).name for path in later.changed_paths
        }
        shared = tuple(
            path
            for path in conflicting or ()
            if PurePosixPath(path).name in both_changed
        )
        explained_by_others = {
            path
            for work, commit, other_commit in (
                (earlier, *commits),
                (later, *reversed(commits)),
            )
            if shared
            for path in self.conflicting_paths(
                first=other_commit, second=work.fork_point_of(commit=commit)
            )
        }
        return ConcurrentPair(
            earlier_number=earlier.listed.number,
            later_number=later.listed.number,
            paths_changed_at_later_start=tuple(
                sorted(earlier.paths_changed_before(moment=later.start))
            ),
            has_text_conflict=None if conflicting is None else bool(shared),
            conflicting_paths=shared,
            paths_conflicting_by_the_pair_alone=tuple(
                path for path in shared if path not in explained_by_others
            ),
            shared_definitions=tuple(
                sorted(earlier.changed_definitions & later.changed_definitions)
            ),
        )

    def conflicting_paths(self, *, first: str, second: str) -> tuple[str, ...]:
        """
        :param first: One commit.
        :param second: Another commit.
        :return: The files git cannot merge the two in.
        """
        merge = self.git.attempt(
            "merge-tree",
            GitOption.WRITE_TREE,
            GitOption.NAME_ONLY,
            GitOption.NO_MESSAGES,
            first,
            second,
        )
        if merge.exit_status == GitMergeTreeExitCode.CONFLICT:
            return tuple(merge.output.splitlines()[1:])
        merge.raise_if_failed()
        return ()

    def record(self) -> RecordedHistory:
        """
        :return: The history to measure forecasts on.
        """
        notes = NotesHistory(self.git)
        described: list[tuple[Work, ItemBeforeStart]] = []
        without_item = []
        for work in sorted(
            (self.work_of(listed=listed) for listed in self.listed),
            key=lambda work: (work.start, work.listed.number),
        ):
            item = notes.item_before_work(work=work)
            if item is None:
                without_item.append(work.listed.number)
                continue
            described.append((work, item))
        pairs, stacked_pair_count, same_item_pair_count = [], 0, 0
        for (earlier, earlier_item), (later, later_item) in combinations(described, 2):
            if later.start >= earlier.end:
                continue
            if earlier_item == later_item or (
                earlier_item.plan_identifier,
                earlier_item.item_identifier,
            ) == (later_item.plan_identifier, later_item.item_identifier):
                same_item_pair_count += 1
                continue
            if later.is_built_on(other=earlier) or not earlier.commits:
                stacked_pair_count += 1
                continue
            pairs.append(self.pair_of(earlier=earlier, later=later))
        return RecordedHistory(
            pull_request_count=len(self.listed),
            without_earlier_item=tuple(without_item),
            pull_requests=tuple(
                ForecastPullRequest(
                    number=work.listed.number,
                    item=item,
                    main_commit=self.main_before(moment=work.start),
                    start=work.start,
                    end=work.end,
                    changed_paths=tuple(sorted(work.changed_paths)),
                )
                for work, item in described
            ),
            stacked_pair_count=stacked_pair_count,
            same_item_pair_count=same_item_pair_count,
            pairs=tuple(pairs),
        )


if __name__ == "__main__":
    recorder = HistoryRecorder(
        git=GitCommandRunner(working_directory=Path(sys.argv[1])),
        listed=ListedPullRequest.read_all(path=RecordedFile.PULL_REQUESTS),
        recorded_at=datetime(2026, 12, 23, 12, tzinfo=UTC),
    )
    history = recorder.record()
    TextFile(path=RecordedFile.HISTORY).write(
        text=json.dumps(history.to_json(), indent=1, ensure_ascii=False) + "\n"
    )
    logger.info(
        f"{len(history.pull_requests)} pull requests, {len(history.pairs)} pairs"
    )
