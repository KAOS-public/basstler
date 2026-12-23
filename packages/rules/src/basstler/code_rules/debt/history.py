"""
The debt of each rule over the first-parent history of a branch.
"""

from __future__ import annotations

import time
from collections.abc import Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field

from basstler.code_rules.debt.comparison import DebtComparison
from basstler.code_rules.debt.record import (
    DebtRecord,
    DebtRecordFile,
    RecordedViolation,
)
from basstler.code_rules.debt.scan import PlacedViolation, RuleChecks
from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner

MERGE_SUBJECT_START = "Merge pull request #"
"""
What the first line of a pull request's merge commit starts with on GitHub.
"""

EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
"""
The object git gives a tree without files, which the first commit is compared with.
"""

# %% the commits


@dataclass(frozen=True, kw_only=True)
class HistoryCommit:
    """
    One commit of the first-parent history.
    """

    commit: str
    """
    The commit.
    """

    base: str
    """
    Its first parent, or the empty tree.
    """

    date: str
    """
    The day it was committed.
    """

    subject: str
    """
    The first line of its message.
    """

    @property
    def pull_request_number(self) -> int | None:
        """
        The pull request it merges, none for any other commit.
        """
        if not self.subject.startswith(MERGE_SUBJECT_START):
            return None
        return int(self.subject.removeprefix(MERGE_SUBJECT_START).split()[0])


@dataclass(frozen=True, kw_only=True)
class DebtHistory:
    """
    Compares every commit of a branch's first-parent history with the one before it.
    """

    git: GitCommandRunner
    """
    The checkout holding the branch.
    """

    checks: RuleChecks
    """
    The rules counted besides ruff's.
    """

    worker_count: int = field(default=4, kw_only=True)
    """
    How many commits are compared at once.
    """

    def commits(self, *, branch: str) -> list[HistoryCommit]:
        """
        :param branch: A branch or commit.
        :return: Its first-parent history, oldest first.
        """
        lines = self.git.run(
            "log",
            GitOption.FIRST_PARENT,
            GitOption.REVERSE,
            "--format=%H%x09%P%x09%cs%x09%s",
            branch,
        ).splitlines()
        commits = []
        for line in lines:
            commit, parents, date, subject = line.split("\t", 3)
            commits.append(
                HistoryCommit(
                    commit=commit,
                    base=[*parents.split(), EMPTY_TREE][0],
                    date=date,
                    subject=subject,
                )
            )
        return commits

    def record_of(self, commit: HistoryCommit) -> DebtRecord:
        """
        :return: What the commit did to the debt.
        """
        start = time.perf_counter()
        comparison = DebtComparison.from_commits(
            git=self.git,
            base=commit.base,
            head=commit.commit,
            checks=self.checks,
            worker_count=1,
        )
        return DebtRecord(
            commit=commit.commit,
            base=commit.base,
            date=commit.date,
            subject=commit.subject,
            pull_request_number=commit.pull_request_number,
            seconds=round(time.perf_counter() - start, 2),
            added=self.recorded(violations=comparison.added),
            removed=self.recorded(violations=comparison.removed),
            left_in_touched_definitions=self.recorded(
                violations=comparison.left_in_touched_definitions
            ),
            count_changes=DebtRecord.count_changes_of(comparison=comparison),
        )

    @staticmethod
    def recorded(
        *, violations: Sequence[PlacedViolation]
    ) -> tuple[RecordedViolation, ...]:
        """
        :return: The violations as a record keeps them.
        """
        return tuple(
            RecordedViolation.from_violation(violation=violation)
            for violation in violations
        )

    def records(self, *, commits: Sequence[HistoryCommit]) -> Iterator[DebtRecord]:
        """
        :return: What each commit did to the debt, in their order.
        """
        with ProcessPoolExecutor(max_workers=self.worker_count) as executor:
            yield from executor.map(self.record_of, commits)

    def extend(self, *, record_file: DebtRecordFile, branch: str) -> list[DebtRecord]:
        """
        Record the commits of a branch the file does not hold yet, saving after each.

        :param record_file: Where the records are kept.
        :param branch: A branch or commit.
        :return: The records of the branch's history, oldest first.
        """
        commits = self.commits(branch=branch)
        known = {record.commit: record for record in record_file.read()}
        missing = [commit for commit in commits if commit.commit not in known]
        for record in self.records(commits=missing):
            known[record.commit] = record
            record_file.write(records=list(known.values()))
        return [known[commit.commit] for commit in commits]
