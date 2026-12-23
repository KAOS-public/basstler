"""
Replay the recorded merges of a window as if ready pull requests were landed in batches,
and compare the hours spent waiting for test runs with landing them one by one.

Every time is GitHub's own; nothing is measured on this machine. Usage, from the
repository's root::

    python -m experiments.batch_landing.replay --clone <a clone holding refs/pull/*/head>
"""

from __future__ import annotations

import json
import math
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from functools import cached_property
from pathlib import Path
from statistics import median

from cyclopts import App

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.github.states import CheckOutcome
from basstler.text_file import TextFile
from experiments.batch_landing.history import (
    HISTORY_FILE,
    MergedPullRequest,
    RecordedAttempt,
    RecordedHistory,
    TimeSpan,
)

RESULT_FILE = HISTORY_FILE.with_name("replay.json")
"""
Where the replay's result is kept.
"""

FULL_RUN_WORKFLOW = "tests.yml"
"""
The workflow whose pass makes a pull request's head tested. The Windows one of a pull
request is skipped until the ready mark, so it dates nothing.
"""

app = App(help=__doc__)
"""
The command.
"""

# %% when a pull request could have been landed


class ReadyRule(StrEnum):
    """
    What dates the moment a pull request could be landed.
    """

    TESTS_AND_READY_MARK = "own head tested and marked ready (judged)"
    """
    The hypothesis's own definition.
    """

    TESTS_ALONE = "own head tested (chosen after seeing data)"
    """
    The ready mark is left out, as it was given seconds before the merge.
    """

    FINAL_HEAD_TESTED = "final head tested (strictest without the mark)"
    """
    The merges of ``main`` one-by-one landing asked for count as the pull request's own.
    """


@dataclass(frozen=True, kw_only=True)
class LandableHead:
    """
    One commit of a pull request, and from when on it could be landed.
    """

    commit: GitCommit
    """
    The commit.
    """

    ready_at: datetime
    """
    When it could be landed.
    """


@dataclass(frozen=True, kw_only=True)
class ReplayedPullRequest:
    """
    One merged pull request, with what the clone says of its commits.
    """

    recorded: MergedPullRequest
    """
    What GitHub recorded.
    """

    git: GitCommandRunner
    """
    A clone holding its commits.
    """

    @property
    def number(self) -> int:
        """
        The pull request's number.
        """
        return self.recorded.pull_request_number

    @cached_property
    def commits_newest_first(self) -> tuple[str, ...]:
        """
        Its first-parent commits when it was merged, its final head first.
        """
        merge = self.recorded.merge_commit
        return tuple(
            self.git.run(
                "rev-list", GitOption.FIRST_PARENT, f"{merge}^1..{merge}^2"
            ).splitlines()
        )

    @cached_property
    def own_changes(self) -> frozenset[str]:
        """
        Every commit it brought into ``main`` that is not a merge.
        """
        merge = self.recorded.merge_commit
        return frozenset(
            self.git.run(
                "rev-list", GitOption.NO_MERGES, f"{merge}^1..{merge}^2"
            ).splitlines()
        )

    @cached_property
    def own_head(self) -> str:
        """
        Its newest commit that is not merely a merge of ``main``.
        """
        return next(
            commit
            for commit in self.commits_newest_first
            if not self.merely_merges_main(commit=commit)
        )

    def merely_merges_main(self, *, commit: str) -> bool:
        """
        :return: Whether *commit* only brings in what ``main`` held when the pull
            request was merged, exactly as git merges it.
        """
        parents = self.git.parents_of(commit=commit)
        if len(parents) != 2:
            return False
        first, second = parents
        return self.git.contains(
            candidate=second, descendant=f"{self.recorded.merge_commit}^1"
        ) and self.git.tree_of(commit=commit) == self.git.automatic_merge_tree(
            first=first, second=second
        )

    def tested_at(self, *, commit: str) -> datetime | None:
        """
        :return: When the tests first passed on *commit* or, when they never finished
            there, on a later commit of the pull request.
        """
        position = self.commits_newest_first.index(commit)
        since = set(self.commits_newest_first[: position + 1])
        return min(
            (
                attempt.ended_at
                for attempt in self.recorded.head_attempts
                if attempt.commit in since
                and attempt.passed
                and attempt.workflow_file_path.name == FULL_RUN_WORKFLOW
            ),
            default=None,
        )

    def first_landable_head(self, *, rule: ReadyRule) -> LandableHead:
        """
        :return: The commit a batch would take first, and when *rule* calls it ready; it
            is ready at the merge at the latest.
        """
        if rule is ReadyRule.FINAL_HEAD_TESTED:
            return self.final_head
        tested_at = self.tested_at(commit=self.own_head) or self.recorded.merged_at
        mark = self.recorded.ready_marked_at
        ready_at = (
            max(tested_at, mark)
            if rule is ReadyRule.TESTS_AND_READY_MARK and mark is not None
            else tested_at
        )
        return LandableHead(
            commit=GitCommit(object_hash=self.own_head),
            ready_at=min(ready_at, self.recorded.merged_at),
        )

    @cached_property
    def final_head(self) -> LandableHead:
        """
        The commit that was really merged, ready once its tests passed.
        """
        final = self.commits_newest_first[0]
        return LandableHead(
            commit=GitCommit(object_hash=final),
            ready_at=min(
                self.tested_at(commit=final) or self.recorded.merged_at,
                self.recorded.merged_at,
            ),
        )

    @property
    def finished_main_run(self) -> RecordedAttempt | None:
        """
        The last run of ``main``'s tests on its merge that was not cancelled.
        """
        return next(
            (
                attempt
                for attempt in reversed(self.recorded.main_attempts)
                if attempt.outcome is not CheckOutcome.CANCELLED
            ),
            None,
        )


# %% the batches


class TreeEvidence(StrEnum):
    """
    What is known of the tests on a batch's tree.
    """

    PASSED = "passed on main"
    """
    ``main`` once held the same tree, and its full run passed.
    """

    FAILED = "failed on main"
    """
    ``main`` once held the same tree, and its full run failed.
    """

    UNKNOWN = "never tested as a whole"
    """
    ``main`` never held the tree, or its run there was cancelled.
    """


@dataclass(frozen=True, kw_only=True)
class ReplayedHistory:
    """
    The recorded pull requests, joined with what a clone says of their commits.
    """

    pull_requests: tuple[ReplayedPullRequest, ...]
    """
    The pull requests, in the order they were really merged.
    """

    git: GitCommandRunner
    """
    A clone holding their commits.
    """

    failing_alone: frozenset[int]
    """
    The pull requests whose real run on ``main`` failed for their own reason, each of
    which costs its batch a bisection.
    """

    @cached_property
    def typical_run_hours(self) -> float:
        """
        The middle length of ``main``'s finished runs, which stands for a cancelled one.
        """
        return median(
            pull_request.finished_main_run.span.hours
            for pull_request in self.pull_requests
            if pull_request.finished_main_run
        )

    @cached_property
    def recorded_evidence(self) -> dict[str, TreeEvidence]:
        """
        What the full run of ``main`` said, by the tree it ran on.
        """
        return {
            self.git.tree_of(commit=pull_request.recorded.merge_commit): (
                TreeEvidence.PASSED if attempt.passed else TreeEvidence.FAILED
            )
            for pull_request in self.pull_requests
            for attempt in (pull_request.finished_main_run,)
            if attempt is not None
        }

    @cached_property
    def requirements(self) -> dict[int, frozenset[int]]:
        """
        The earlier merged pull requests whose commits each one's own head carries.
        """
        carried = {
            pull_request.number: set(
                self.git.run(
                    "rev-list", GitOption.NO_MERGES, pull_request.own_head
                ).splitlines()
            )
            for pull_request in self.pull_requests
        }
        return {
            later.number: frozenset(
                earlier.number
                for earlier in self.pull_requests[:position]
                if earlier.own_changes & carried[later.number]
            )
            for position, later in enumerate(self.pull_requests)
        }


@dataclass(frozen=True, kw_only=True)
class ReplayedBatch:
    """
    One batch of the replay.
    """

    started_at: datetime
    """
    When its test run started.
    """

    run_hours: float
    """
    How long one full run of it takes.
    """

    landed: tuple[int, ...]
    """
    The pull requests landed, by number.
    """

    conflicting: tuple[int, ...]
    """
    The pull requests left out as git finds a conflict.
    """

    evidence: TreeEvidence
    """
    What is known of the tests on its tree.
    """

    waiting_hours: float
    """
    How long landing stood still for it, its bisection included.
    """


@dataclass(kw_only=True)
class BatchReplay:
    """
    The state of a simulated ``main`` while ready pull requests are landed in batches.
    """

    history: ReplayedHistory
    """
    The pull requests landed.
    """

    rule: ReadyRule
    """
    What makes a pull request ready.
    """

    largest_batch: int
    """
    How many pull requests one batch may hold.
    """

    hold: timedelta = timedelta()
    """
    How long landing lets further pull requests gather after the first one is ready.
    """

    runs_per_batch: int = 1
    """
    How many full runs landing a batch waits for: two when ``main``'s own run after it
    is waited for as well.
    """

    heads: dict[int, LandableHead] = field(init=False)
    """
    The head each pull request not yet landed would be landed from.
    """

    main_commit: GitCommit = field(init=False)
    """
    The simulated ``main``.
    """

    now: datetime = field(init=False)
    """
    The simulated time.
    """

    def __post_init__(self) -> None:
        """
        Start from ``main`` before the first merge, when the first pull request is ready.
        """
        self.heads = {
            pull_request.number: pull_request.first_landable_head(rule=self.rule)
            for pull_request in self.history.pull_requests
        }
        first_merge = self.history.pull_requests[0].recorded.merge_commit
        self.main_commit = GitCommit(
            object_hash=self.history.git.commit_at(reference=f"{first_merge}^1")
        )
        self.now = min(head.ready_at for head in self.heads.values())

    def run(self) -> tuple[ReplayedBatch, ...]:
        """
        Land every pull request, a batch at a time.

        :return: The batches, in order.
        """
        batches: list[ReplayedBatch] = []
        while self.heads:
            self.now = max(
                self.now,
                min(head.ready_at for head in self.heads.values()) + self.hold,
            )
            batch = self.land_next_batch()
            if batch is not None:
                batches.append(batch)
        return tuple(batches)

    def land_next_batch(self) -> ReplayedBatch | None:
        """
        :return: The batch of what is ready now; none when nothing was, which moves the
            time on to when something is.
        """
        landed: list[ReplayedPullRequest] = []
        conflicting: list[int] = []
        base = self.main_commit
        for pull_request in self.ready_pull_requests():
            if len(landed) == self.largest_batch:
                break
            waiting_for = (
                self.history.requirements[pull_request.number] & self.heads.keys()
            )
            if waiting_for - {member.number for member in landed}:
                continue
            merge = self.history.git.merge_commit(
                first=self.main_commit,
                second=self.heads[pull_request.number].commit,
                message=f"Land {pull_request.number}",
            )
            if merge.conflicted_paths:
                conflicting.append(pull_request.number)
                self.heads[pull_request.number] = pull_request.final_head
                continue
            self.main_commit = GitCommit(object_hash=merge.object_hash)
            landed.append(pull_request)
        if not landed:
            self.now = min(
                (
                    head.ready_at
                    for head in self.heads.values()
                    if head.ready_at > self.now
                ),
                default=self.now,
            )
            return None
        return self.finish_batch(landed=landed, conflicting=conflicting, base=base)

    def ready_pull_requests(self) -> list[ReplayedPullRequest]:
        """
        :return: The pull requests ready by now, longest ready first, each after those
            it requires.
        """
        merge_order = {
            pull_request.number: position
            for position, pull_request in enumerate(self.history.pull_requests)
        }
        ready = [
            pull_request
            for pull_request in self.history.pull_requests
            if pull_request.number in self.heads
            and self.heads[pull_request.number].ready_at <= self.now
        ]
        ordered: list[ReplayedPullRequest] = []
        for pull_request in sorted(
            ready, key=lambda candidate: self.heads[candidate.number].ready_at
        ):
            required = self.history.requirements[pull_request.number]
            chain = [
                candidate
                for candidate in ready
                if candidate.number in required and candidate not in ordered
            ]
            chain.sort(key=lambda candidate: merge_order[candidate.number])
            ordered.extend(
                candidate
                for candidate in (*chain, pull_request)
                if candidate not in ordered
            )
        return ordered

    def finish_batch(
        self,
        *,
        landed: list[ReplayedPullRequest],
        conflicting: list[int],
        base: GitCommit,
    ) -> ReplayedBatch:
        """
        Let the batch's test runs pass, and take its pull requests off those waiting.
        """
        run_hours = max(
            pull_request.finished_main_run.span.hours
            if pull_request.finished_main_run
            else self.history.typical_run_hours
            for pull_request in landed
        )
        numbers = tuple(pull_request.number for pull_request in landed)
        culprits = len(set(numbers) & self.history.failing_alone)
        runs = self.runs_per_batch + culprits * self.runs_to_drop_a_culprit(
            batch_size=len(numbers)
        )
        batch = ReplayedBatch(
            started_at=self.now,
            run_hours=run_hours,
            landed=numbers,
            conflicting=tuple(conflicting),
            evidence=self.history.recorded_evidence.get(
                self.history.git.tree_of(commit=self.main_commit.object_hash),
                TreeEvidence.UNKNOWN,
            ),
            waiting_hours=runs * run_hours,
        )
        for number in numbers:
            del self.heads[number]
        self.now += timedelta(hours=batch.waiting_hours)
        return batch

    @staticmethod
    def runs_to_drop_a_culprit(*, batch_size: int) -> int:
        """
        :return: The further runs one culprit costs its batch: the whole batch once
            more, the halvings, and the rest of the batch without it.
        """
        if batch_size == 1:
            return 1
        return 2 + math.ceil(math.log2(batch_size))


# %% the comparison


@dataclass(frozen=True, kw_only=True)
class RuleResult:
    """
    What batches save under one rule for being ready.
    """

    rule: ReadyRule
    """
    The rule.
    """

    largest_batch: int
    """
    How many pull requests one batch could hold.
    """

    hold_hours: float
    """
    How long landing let further pull requests gather before each batch.
    """

    waiting_hours: float
    """
    How long landing waited for batches.
    """

    share_of_one_by_one: float
    """
    That, divided by the simulated one-by-one hours.
    """

    share_of_recorded: float
    """
    That, divided by the recorded hours.
    """

    share_of_recorded_with_main_awaited: float
    """
    The recorded share when ``main``'s own run after each batch is waited for too.
    """

    mean_hours_until_landed: float
    """
    How long a pull request waits on average from ready until landed.
    """

    batches: tuple[ReplayedBatch, ...]
    """
    The batches.
    """


@dataclass(frozen=True, kw_only=True)
class ReplayResult:
    """
    The replay of one window.
    """

    pull_request_count: int
    """
    The pull requests merged.
    """

    recorded_main_runs: dict[str, int]
    """
    How many attempts at ``main``'s tests there were, by how they ended.
    """

    recorded_waiting_hours: float
    """
    How long a run of ``main``'s tests was in progress.
    """

    one_by_one_hours: float
    """
    How long every pull request's run takes, one after another.
    """

    typical_run_minutes: float
    """
    The middle length of one finished run.
    """

    marks_within_two_minutes_of_the_merge: int
    """
    The pull requests marked ready at most two minutes before they were merged.
    """

    rules: tuple[RuleResult, ...]
    """
    What batches save, by rule and largest batch.
    """


@dataclass(frozen=True, kw_only=True)
class HistoryReplay:
    """
    Every simulation over one recorded history.
    """

    history: RecordedHistory
    """
    The recorded history.
    """

    git: GitCommandRunner
    """
    A clone holding its commits.
    """

    failing_alone: frozenset[int] = frozenset({513})
    """
    Pull request 513 broke ``main``'s Windows tests, fixed by 516. The failures after 483
    and 534 were 513's again and a test depending on timing.
    """

    @cached_property
    def replayed(self) -> ReplayedHistory:
        """
        The history, joined with the clone.
        """
        return ReplayedHistory(
            pull_requests=tuple(
                ReplayedPullRequest(recorded=recorded, git=self.git)
                for recorded in self.history.pull_requests
            ),
            git=self.git,
            failing_alone=self.failing_alone,
        )

    @cached_property
    def main_attempts(self) -> tuple[RecordedAttempt, ...]:
        """
        Every attempt at ``main``'s tests.
        """
        return tuple(
            attempt
            for recorded in self.history.pull_requests
            for attempt in recorded.main_attempts
        )

    @cached_property
    def recorded_waiting_hours(self) -> float:
        """
        How long at least one run of ``main``'s tests was in progress.
        """
        joined: list[TimeSpan] = []
        for span in sorted(
            (attempt.span for attempt in self.main_attempts),
            key=lambda span: span.start,
        ):
            if not joined or span.start > joined[-1].end:
                joined.append(span)
                continue
            last = joined.pop()
            joined.append(TimeSpan(start=last.start, end=max(last.end, span.end)))
        return sum(span.hours for span in joined)

    def simulate(
        self,
        *,
        rule: ReadyRule,
        largest_batch: int,
        runs_per_batch: int = 1,
        hold: timedelta = timedelta(),
    ) -> tuple[ReplayedBatch, ...]:
        """
        :return: The batches landed under *rule*.
        """
        return BatchReplay(
            history=self.replayed,
            rule=rule,
            largest_batch=largest_batch,
            hold=hold,
            runs_per_batch=runs_per_batch,
        ).run()

    def result_of(
        self, *, rule: ReadyRule, largest_batch: int, hold: timedelta = timedelta()
    ) -> RuleResult:
        """
        :return: What batches of at most *largest_batch* save under *rule*, each held
            back for *hold*.
        """
        batches = self.simulate(rule=rule, largest_batch=largest_batch, hold=hold)
        one_by_one = self.hours_of(batches=self.simulate(rule=rule, largest_batch=1))
        main_awaited = self.simulate(
            rule=rule, largest_batch=largest_batch, runs_per_batch=2, hold=hold
        )
        ready = {
            pull_request.number: pull_request.first_landable_head(rule=rule).ready_at
            for pull_request in self.replayed.pull_requests
        }
        delays = [
            (batch.started_at - ready[number]).total_seconds() / 3600
            + batch.waiting_hours
            for batch in batches
            for number in batch.landed
        ]
        hours = self.hours_of(batches=batches)
        return RuleResult(
            rule=rule,
            largest_batch=largest_batch,
            hold_hours=hold.total_seconds() / 3600,
            waiting_hours=hours,
            share_of_one_by_one=hours / one_by_one,
            share_of_recorded=hours / self.recorded_waiting_hours,
            share_of_recorded_with_main_awaited=self.hours_of(batches=main_awaited)
            / self.recorded_waiting_hours,
            mean_hours_until_landed=sum(delays) / len(delays),
            batches=batches,
        )

    @staticmethod
    def hours_of(*, batches: tuple[ReplayedBatch, ...]) -> float:
        """
        :return: How long landing waited for *batches*.
        """
        return sum(batch.waiting_hours for batch in batches)

    def result(
        self, *, batch_sizes: tuple[int, ...], hold_hours: tuple[float, ...]
    ) -> ReplayResult:
        """
        :param batch_sizes: The largest batches compared.
        :param hold_hours: The holds compared, for batches of any size.
        :return: Every simulation.
        """
        outcomes = [attempt.outcome for attempt in self.main_attempts]
        first_rule = next(iter(ReadyRule))
        return ReplayResult(
            pull_request_count=len(self.history.pull_requests),
            recorded_main_runs={
                outcome: outcomes.count(outcome) for outcome in sorted(set(outcomes))
            },
            recorded_waiting_hours=self.recorded_waiting_hours,
            one_by_one_hours=self.hours_of(
                batches=self.simulate(rule=first_rule, largest_batch=1)
            ),
            typical_run_minutes=60
            * median(
                attempt.span.hours
                for attempt in self.main_attempts
                if attempt.outcome is not CheckOutcome.CANCELLED
            ),
            marks_within_two_minutes_of_the_merge=sum(
                recorded.ready_marked_at is not None
                and recorded.merged_at - recorded.ready_marked_at
                <= timedelta(minutes=2)
                for recorded in self.history.pull_requests
            ),
            rules=tuple(
                self.result_of(rule=rule, largest_batch=largest)
                for rule in ReadyRule
                for largest in batch_sizes
            )
            + tuple(
                self.result_of(
                    rule=ReadyRule.TESTS_ALONE,
                    largest_batch=len(self.history.pull_requests),
                    hold=timedelta(hours=hours),
                )
                for hours in hold_hours
            ),
        )


# %% the command


@app.default
def replay(
    *,
    clone: Path,
    batch_sizes: tuple[int, ...] = (1, 2, 3, 100),
    hold_hours: tuple[float, ...] = (0.5, 1, 2, 4, 8),
) -> None:
    """
    Replay the recorded history, print what batches save and keep every batch.

    :param clone: A clone holding ``main`` and ``refs/pull/*/head``.
    :param batch_sizes: The largest batches to compare.
    :param hold_hours: How long to let pull requests gather before each batch, compared
        for batches of any size.
    """
    result = HistoryReplay(
        history=RecordedHistory.read(), git=GitCommandRunner(working_directory=clone)
    ).result(batch_sizes=batch_sizes, hold_hours=hold_hours)
    TextFile(path=RESULT_FILE).write(
        text=json.dumps(asdict(result), indent=1, default=str) + "\n"
    )
    ended = ", ".join(
        f"{count} {outcome}" for outcome, count in result.recorded_main_runs.items()
    )
    lines = [
        f"{result.pull_request_count} pull requests; runs of main's tests: {ended}",
        f"one finished run: {result.typical_run_minutes:.1f} min in the middle",
        "marked ready within 2 min of the merge: "
        f"{result.marks_within_two_minutes_of_the_merge}",
        f"recorded waiting: {result.recorded_waiting_hours:.1f} h; "
        f"simulated one by one: {result.one_by_one_hours:.1f} h",
        "",
        "| Ready when | Hold | Largest allowed | Batches | Biggest | Waiting h | "
        "Of one by one | Of recorded | Of recorded, main's run awaited too | "
        "Mean h from ready to landed | Tree passed / failed / never tested |",
        f"|{'---|' * 11}",
    ]
    for entry in result.rules:
        evidence = [batch.evidence for batch in entry.batches]
        counted = " / ".join(str(evidence.count(kind)) for kind in TreeEvidence)
        lines.append(
            f"| {entry.rule} | {entry.hold_hours:g} h | {entry.largest_batch} | "
            f"{len(entry.batches)} | "
            f"{max(len(batch.landed) for batch in entry.batches)} | "
            f"{entry.waiting_hours:.1f} | {entry.share_of_one_by_one:.2f} | "
            f"{entry.share_of_recorded:.2f} | "
            f"{entry.share_of_recorded_with_main_awaited:.2f} | "
            f"{entry.mean_hours_until_landed:.2f} | {counted} |"
        )
    sys.stdout.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    app()
