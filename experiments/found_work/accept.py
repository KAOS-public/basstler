"""
The accept check of the found-work loop: refuses a finding that is not proven, already
in work or already on record, and proves the commit built for one.
"""

from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from enum import StrEnum
from functools import cached_property, partial
from itertools import groupby
from pathlib import Path, PurePosixPath
from typing import Self

from cyclopts import App

from basstler.affected_tests import PytestExitStatus
from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner, HasGitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.commit_range import CommitRange
from basstler.git.worktree import ScratchWorktree
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.repository_access import GitHubRepository
from basstler.json_model import ValidatedJSONModel
from basstler.program_call import ProgramCall
from basstler.text_file import TextFile

TESTS_DIRECTORY = "tests"
"""
The directory each distribution keeps its tests in.
"""

BASSTLER = Repository(owner="KAOS-public", name="basstler")
"""
The repository whose open pull requests are work already begun.
"""

HEADS = "refs/pull-requests"
"""
Where the head of every pull request is fetched to.
"""

app = App(help="Accept findings, prove what was built for them, and show the record.")
"""
The commands of the loop.
"""

# %% the record


class FindingState(StrEnum):
    """
    What became of a finding.
    """

    FOUND = "found"
    ACCEPTED = "accepted"
    REFUSED = "refused"
    KEPT = "kept"
    THROWN_AWAY = "thrown away"


class FindingKind(StrEnum):
    """
    What a finder was asked for.
    """

    DEFECT = "defect"
    CAPABILITY = "capability"


class Finding(ValidatedJSONModel):
    """
    One problem a finder handed over, and what became of it.
    """

    title: str
    """
    The problem in one line.
    """

    kind: FindingKind
    """
    What the finder was asked for.
    """

    today: str
    """
    What goes wrong today, and who meets it.
    """

    place: str
    """
    The source file to change and the name in it, as ``path::name``.
    """

    test_commit: str
    """
    The commit on main that adds nothing but the failing test.
    """

    tests: tuple[str, ...]
    """
    The pytest ids of the tests that fail today.
    """

    expected_failure: str
    """
    Text those tests print when they fail for the reason the finding states.
    """

    seen: str = ""
    """
    How often the input that triggers it occurs in the repository's own plans, pull
    requests or history, and how that was counted.
    """

    state: FindingState = FindingState.FOUND
    """
    What became of it.
    """

    note: str = ""
    """
    Why it is in that state.
    """

    @property
    def source_path(self) -> PurePosixPath:
        """
        The source file of :attr:`place`.
        """
        return PurePosixPath(self.place.partition("::")[0])


@dataclass(frozen=True, kw_only=True)
class RecordedFinding:
    """
    A finding and the file of the record it is kept in.
    """

    path: Path
    """
    Its file.
    """

    finding: Finding
    """
    What the file says.
    """

    @classmethod
    def read(cls, *, path: Path) -> Self:
        """
        :param path: A file of the record.
        :return: The finding it holds.
        """
        data = json.loads(TextFile(path=path).read())
        return cls(path=path, finding=Finding.from_json(data=data))

    def decide(self, *, state: FindingState, note: str) -> None:
        """
        Write down what became of the finding.
        """
        decided = replace(self.finding, state=state, note=note)
        text = json.dumps(decided.to_json(), indent=2, ensure_ascii=False)
        TextFile(path=self.path).write(text=f"{text}\n")

    def others(self) -> Iterator[RecordedFinding]:
        """
        :return: Every other finding of the same record.
        """
        for path in sorted(self.path.parent.glob("*.json")):
            if path != self.path:
                yield self.read(path=path)


# %% running a commit's tests on another commit


@dataclass(frozen=True, kw_only=True)
class PytestRun:
    """
    How a run of tests ended.
    """

    status: int
    """
    The status pytest exited with.
    """

    output: str
    """
    What it printed.
    """

    @property
    def passed(self) -> bool:
        """
        Whether every test ran and passed.
        """
        return PytestExitStatus.passes(status=self.status)


@dataclass(frozen=True, kw_only=True)
class TransplantedTests(HasGitCommandRunner):
    """
    The test files a commit changes, run on other commits in a worktree of their own.
    """

    commit: str
    """
    The commit holding the tests.
    """

    pytest: tuple[str, ...] = ("uv", "run", "--frozen", "--all-packages", "pytest")
    """
    The command that runs pytest in a fresh worktree.
    """

    @cached_property
    def paths(self) -> tuple[str, ...]:
        """
        Every file the commit changes below a directory of tests or their helpers.
        """
        (parent,) = self.git.parents_of(commit=self.commit)
        changes = CommitRange(
            git=self.git,
            base_commit=GitCommit(object_hash=parent),
            head_commit=GitCommit(object_hash=self.commit),
        ).file_changes()
        return tuple(
            change.path.as_posix()
            for change in changes
            if TESTS_DIRECTORY in change.path.parts
            or change.path.is_relative_to("test_support")
        )

    @property
    def test_modules(self) -> tuple[str, ...]:
        """
        The files of :attr:`paths` pytest collects.
        """
        return tuple(
            path for path in self.paths if PurePosixPath(path).match("test_*.py")
        )

    def run_on(self, *, commit: str, tests: tuple[str, ...]) -> PytestRun:
        """
        :param commit: The commit whose sources are tested.
        :param tests: The pytest ids to run.
        :return: How they ended there, each distribution's tests run on their own.
        """
        with ScratchWorktree.added_to(git=self.git) as worktree:
            worktree.run("checkout", GitOption.QUIET, GitOption.DETACH, commit)
            worktree.run("checkout", self.commit, GitOption.END_OF_OPTIONS, *self.paths)
            words = ("env", "-C", worktree.working_directory.as_posix(), *self.pytest)
            completed = [
                ProgramCall.from_words(words=(*words, "-q", *suite)).run()
                for _, suite in groupby(
                    sorted(tests), key=lambda test: test.partition(TESTS_DIRECTORY)[0]
                )
            ]
        return PytestRun(
            status=max(run.returncode for run in completed),
            output="\n".join(run.stdout + run.stderr for run in completed),
        )


# %% the reasons to refuse a finding


@dataclass(frozen=True, kw_only=True)
class Refusal(HasGitCommandRunner, ABC):
    """
    One reason a finding may be refused for.
    """

    main: str
    """
    The commit of today's main.
    """

    tests: TransplantedTests
    """
    The finding's tests.
    """

    @abstractmethod
    def reason(self, *, recorded: RecordedFinding) -> str | None:
        """
        :param recorded: The finding asked about.
        :return: Why it is refused, ``None`` when this says nothing against it.
        """


@dataclass(frozen=True, kw_only=True)
class AlreadyOnRecord(Refusal):
    """
    The record holds a finding at the same place.
    """

    def reason(self, *, recorded: RecordedFinding) -> str | None:
        for other in recorded.others():
            if other.finding.place == recorded.finding.place:
                return f"{other.path.name} is at the same place: {other.finding.title}"
        return None


@dataclass(frozen=True, kw_only=True)
class NotProven(Refusal):
    """
    The tests do not fail on today's main for the reason the finding states.
    """

    def reason(self, *, recorded: RecordedFinding) -> str | None:
        finding = recorded.finding
        run = self.tests.run_on(commit=self.main, tests=finding.tests)
        if run.status != PytestExitStatus.TESTS_FAILED:
            return f"pytest exits with {run.status} on main:\n{run.output[-2000:]}"
        if finding.expected_failure not in run.output:
            return f"the tests fail for another reason:\n{run.output[-2000:]}"
        return None


@dataclass(frozen=True, kw_only=True)
class AlreadyInWork(Refusal):
    """
    An open pull request makes the tests pass.
    """

    def reason(self, *, recorded: RecordedFinding) -> str | None:
        self.git.fetch(f"+refs/pull/*/head:{HEADS}/*", remote="origin")
        finding = recorded.finding
        merges = {
            reference.number: self.commit_with_main(head=head)
            for reference in self.open_pull_requests()
            for head in [self.git.commit_at(reference=f"{HEADS}/{reference.number}")]
            if self.changes_file(path=finding.source_path, head=head)
        }
        run = partial(self.tests.run_on, tests=finding.tests)
        with ThreadPoolExecutor(max_workers=os.cpu_count()) as workers:
            runs = workers.map(lambda commit: run(commit=commit), merges.values())
            repairing = [
                f"#{number}"
                for number, ended in zip(merges, runs, strict=True)
                if ended.passed
            ]
        print(f"ran the tests on {len(merges)} open pull requests")
        return f"{', '.join(repairing)} makes the tests pass" if repairing else None

    def commit_with_main(self, *, head: str) -> str:
        """
        :param head: The head commit of a pull request.
        :return: The pull request on today's main, or its head where they conflict.
        """
        merged = self.git.merge_commit(
            first=GitCommit(object_hash=self.main),
            second=GitCommit(object_hash=head),
            message="The pull request on today's main",
        )
        return head if merged.conflicted_paths else merged.object_hash

    def open_pull_requests(self) -> tuple[PullRequestReference, ...]:
        """
        :return: Every pull request open on the repository.
        """
        records = GitHubRepository.from_environment(
            repository=BASSTLER
        ).open_pull_requests()
        return tuple(
            PullRequestReference(repository=BASSTLER, number=record["number"])
            for record in records
        )

    def changes_file(self, *, path: PurePosixPath, head: str) -> bool:
        """
        :param path: A file of main.
        :param head: The head commit of a pull request.
        :return: Whether the pull request changes the file, told by its name and
            directory since packages move; one that shares no history with main counts
            as changing none.
        """
        if not self.git.share_history(first=self.main, second=head):
            print(f"not checked, shares no history with main: {head}")
            return False
        changes = CommitRange(
            git=self.git,
            base_commit=GitCommit(
                object_hash=self.git.merge_base(first=self.main, second=head)
            ),
            head_commit=GitCommit(object_hash=head),
        ).file_changes()
        return any(change.path.parts[-2:] == path.parts[-2:] for change in changes)


# %% the commands


@app.command
def accept(path: Path, *, main: str = "origin/main") -> None:
    """
    Accept a finding or refuse it, and write the answer into its file.

    :param path: The finding's file in the record.
    :param main: The reference of today's main.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    recorded = RecordedFinding.read(path=path)
    tests = TransplantedTests(git=git, commit=recorded.finding.test_commit)
    commit = git.commit_at(reference=main)
    for refusal in (AlreadyOnRecord, NotProven, AlreadyInWork):
        reason = refusal(git=git, main=commit, tests=tests).reason(recorded=recorded)
        if reason is not None:
            recorded.decide(state=FindingState.REFUSED, note=reason)
            print(f"refused: {reason}")
            return
    recorded.decide(state=FindingState.ACCEPTED, note=f"fails on {commit[:9]}")
    print("accepted")


@app.command
def prove(commit: str, *, main: str = "origin/main") -> None:
    """
    Say whether a commit applies to today's main alone and its tests need it.

    :param commit: The commit built for a finding.
    :param main: The reference of today's main.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    with ScratchWorktree.added_to(git=git) as worktree:
        worktree.run("checkout", GitOption.QUIET, GitOption.DETACH, main)
        applied = worktree.attempt("cherry-pick", commit)
        alone = worktree.commit_at(reference="HEAD")
    print(f"applies to {main} alone: {applied.succeeded}")
    tests = TransplantedTests(git=git, commit=commit)
    without = tests.run_on(commit=main, tests=tests.test_modules)
    print(f"tests fail without it: {not without.passed}")
    within = tests.run_on(commit=alone, tests=tests.test_modules)
    print(f"tests pass with it: {within.passed}")
    if not within.passed:
        print(within.output[-2000:])


@app.command
def show(directory: Path) -> None:
    """
    Print the record as a finder reads it, one line for each finding.

    :param directory: The record.
    """
    for path in sorted(directory.glob("*.json")):
        finding = RecordedFinding.read(path=path).finding
        print(f"- {finding.title} ({finding.place}): {finding.state}")


if __name__ == "__main__":
    app()
