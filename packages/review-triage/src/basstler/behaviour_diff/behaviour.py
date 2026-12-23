"""
Compares what the functions a change touches do before and after it.
"""

from __future__ import annotations

import itertools
import time
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import Path, PurePosixPath
from typing import Any

from basstler.behaviour_diff.call_comparison import (
    CallPair,
    CallSource,
    CallVerdict,
    CleanedCall,
    ComparedCall,
    OutcomePart,
    RepeatedRuns,
    SideComparison,
    SourceFinding,
)
from basstler.behaviour_diff.functions import ComparedFunction, FunctionComparison
from basstler.behaviour_diff.runs import ProbedCheckout, RecordedCall, Recording
from basstler.behaviour_diff.test_files import ImportGraph, NearbyTests
from basstler.directory_tree import DirectoryTree
from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange

# %% the result


@dataclass(frozen=True, kw_only=True)
class FunctionFinding:
    """
    What is known about one function.
    """

    function: ComparedFunction
    """
    The function.
    """

    sources: tuple[SourceFinding, ...]
    """
    What each way of getting calls shows.
    """

    @property
    def shows_difference(self) -> bool:
        """
        Whether any way shows a difference.
        """
        return any(source.shows_difference for source in self.sources)

    @property
    def recorded_same_calls(self) -> tuple[ComparedCall, ...]:
        """
        The calls of tests, not made-up ones, that did the same: those of the way with the
        most.
        """
        return max(
            (
                source.with_verdict(CallVerdict.SAME)
                for source in self.sources
                if source.source is not CallSource.MADE_UP
            ),
            key=len,
            default=(),
        )


@dataclass(frozen=True, kw_only=True)
class BehaviourReport:
    """
    What a change makes functions do differently.
    """

    base: str
    """
    The commit before the change.
    """

    head: str
    """
    The commit after the change.
    """

    findings: tuple[FunctionFinding, ...]
    """
    The functions whose code changed.
    """

    unchanged: tuple[ComparedFunction, ...]
    """
    The functions whose text or place changed, but not their code.
    """

    seconds: dict[str, float]
    """
    How long each step took.
    """

    tests: tuple[str, ...]
    """
    The tests run on both commits.
    """


# %% choosing among the tests that call a function


@dataclass(frozen=True, kw_only=True)
class TestChoice:
    """
    Chooses few tests that show each function called in many ways.
    """

    __test__ = False

    recording: Recording
    """
    A run of all tests to choose from.
    """

    tests_for_each_function: int = 10
    """
    How many tests are chosen for one function, beyond those that run a changed line no
    other chosen one does.
    """

    enough_calls: int = 60
    """
    How many calls of a function are enough.
    """

    def tests(self, functions: Iterable[ComparedFunction]) -> list[str]:
        """
        :return: The tests chosen, in order.
        """
        chosen: set[str] = set()
        for function in functions:
            chosen.update(self.tests_of(function))
        return sorted(chosen)

    def tests_of(self, function: ComparedFunction) -> list[str]:
        """
        :return: The tests chosen for one function: first those running a changed line no
            earlier one does, the quickest first, then further quick ones.
        """
        by_test: dict[str, list[RecordedCall]] = defaultdict(list)
        for call in self.recording.by_function.get(function.name, ()):
            if self.recording.outcomes.get(call.test) == "passed":
                by_test[call.test].append(call)
        seconds = self.recording.test_seconds
        ordered = sorted(by_test, key=lambda test: (seconds[test], test))
        changed_lines = function.changed_lines[1]
        covered: set[int] = set()
        chosen: list[str] = []
        for test in ordered:
            lines = changed_lines.intersection(
                line for call in by_test[test] for line in call.lines
            )
            if lines - covered:
                covered |= lines
                chosen.append(test)
        calls = sum(len(by_test[test]) for test in chosen)
        for test in ordered:
            if len(chosen) >= self.tests_for_each_function or calls > self.enough_calls:
                break
            if test not in chosen:
                chosen.append(test)
                calls += len(by_test[test])
        return chosen


# %% the copies of the two commits


@dataclass(frozen=True, kw_only=True)
class CommitCopies:
    """
    Two copies of each commit, so that every run has a repetition elsewhere.
    """

    head: ProbedCheckout
    """
    The head.
    """

    head_repetition: ProbedCheckout
    """
    The head again.
    """

    base: ProbedCheckout
    """
    The base, holding the tests of the head.
    """

    base_repetition: ProbedCheckout
    """
    The base with its own tests.
    """

    @classmethod
    def make(
        cls, change: CommitRange, functions: Sequence[ComparedFunction], work: Path
    ) -> CommitCopies:
        """
        :param change: The two commits.
        :param functions: The functions whose calls the copies record.
        :param work: The directory the copies are made in.
        :return: The copies.
        """
        base = {function.name: function.base for function in functions}
        head = {function.name: function.head for function in functions}

        def make_one(name: str) -> ProbedCheckout:
            is_head = name.startswith("head")
            return replace(
                ProbedCheckout.added_to(
                    change.git,
                    commit=change.head_commit if is_head else change.base_commit,
                    name=name,
                    work=work,
                ),
                functions=head if is_head else base,
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            copies = cls(
                **dict(
                    zip(
                        ("head", "head_repetition", "base", "base_repetition"),
                        pool.map(make_one, ("head1", "head2", "base1", "base2")),
                        strict=True,
                    )
                ),
            )
        copies.take_tests_of_the_head(change)
        return copies

    def take_tests_of_the_head(self, change: CommitRange) -> None:
        """
        Replace the tests of :attr:`base` by those of the head.
        """
        git = GitCommandRunner(working_directory=self.base.directory)
        patterns = ("packages/*/tests", "test_support")
        git.run(
            "rm", GitOption.QUIET, "-r", "--ignore-unmatch", "--", *patterns
        )
        held = [
            path.relative_to(self.head.directory).as_posix()
            for pattern in patterns
            for path in self.head.directory.glob(pattern)
        ]
        git.run("checkout", GitOption.QUIET, change.head_commit, "--", *held)

    @property
    def all(self) -> tuple[ProbedCheckout, ...]:
        """
        The four copies.
        """
        return self.head, self.head_repetition, self.base, self.base_repetition


# %% finding tests


@dataclass(frozen=True, kw_only=True)
class TestSearch:
    """
    Finds tests calling the functions, by running test files near them.
    """

    __test__ = False

    checkout: ProbedCheckout
    """
    The copy they are run in.
    """

    functions: Sequence[ComparedFunction]
    """
    The functions.
    """

    processes: int
    """
    How many tests run at once.
    """

    seconds: float
    """
    How long the search may take.
    """

    enough_calls: int = 10
    """
    How many calls of a function end its search, when one of them runs a changed line.
    """

    files_at_first: int = 3
    """
    How many files are run for a function at first; each round runs as many more.
    """

    def recording(self) -> Recording:
        """
        Run a few files for each function at a time, until each is called often enough,
        no file is left or the time is up.

        :return: Everything recorded on the way.
        """
        nearby = NearbyTests(graph=ImportGraph(checkout=self.checkout.directory))
        waiting = {each.name: list(nearby.files_for(each)) for each in self.functions}
        joined = Recording(directories=(), places=())
        tried: dict[PurePosixPath, None] = {}
        end = time.monotonic() + self.seconds
        for round_number in itertools.count(1):
            files: dict[PurePosixPath, None] = {}
            for function in self.functions:
                if not self.is_seen_enough(function, joined):
                    queue = waiting[function.name]
                    count = self.files_at_first * round_number
                    files.update(dict.fromkeys(queue[:count]))
                    del queue[:count]
            left = end - time.monotonic()
            if not files or left < 1:
                return joined
            fresh = [file for file in files if file not in tried]
            tried.update(files)
            if fresh:
                run = self.checkout.run_tests(
                    f"search{round_number}",
                    files=fresh,
                    processes=self.processes,
                    seconds=left,
                )
                joined = Recording(
                    directories=(*joined.directories, *run.directories), places=()
                )
        return joined

    def is_seen_enough(self, function: ComparedFunction, recording: Recording) -> bool:
        """
        :return: Whether a recording holds enough calls of a function.
        """
        calls = recording.by_function.get(function.name, ())
        changed = function.changed_lines[1]
        runs_the_change = not changed or any(
            not changed.isdisjoint(call.lines) for call in calls
        )
        return len(calls) >= self.enough_calls and runs_the_change


# %% calling functions by themselves


@dataclass(frozen=True, kw_only=True)
class Replays:
    """
    Calls functions outside any test, on both sides, twice each.
    """

    copies: CommitCopies
    """
    The copies of both commits.
    """

    functions: Sequence[ComparedFunction]
    """
    The functions.
    """

    recorded: Sequence[Recording]
    """
    What tests recorded on the base.
    """

    inputs_for_each_function: int = 40
    """
    How many recorded inputs of one function are replayed.
    """

    @cached_property
    def recorded_calls(self) -> dict[str, list[CleanedCall]]:
        """
        One recorded call for each different input of each function.
        """
        calls: dict[str, list[CleanedCall]] = {}
        for function in self.functions:
            different: dict[str, CleanedCall] = {}
            for recording in self.recorded:
                for call in recording.by_function.get(function.name, ()):
                    cleaned = RepeatedRuns.cleaned_call(call, recording)
                    different.setdefault(cleaned.input_text, cleaned)
            calls[function.name] = list(different.values())[
                : self.inputs_for_each_function
            ]
        return calls

    def findings(self) -> dict[str, tuple[SourceFinding, SourceFinding]]:
        """
        :return: What the recorded and the made-up inputs show of each function.
        """
        by_suite: dict[str, list[ComparedFunction]] = defaultdict(list)
        for function in self.functions:
            calls = self.recorded_calls[function.name]
            suite = calls[0].call.test.partition("/tests/")[0] if calls else ""
            by_suite[suite].append(function)
        findings: dict[str, tuple[SourceFinding, SourceFinding]] = {}
        for number, (suite, functions) in enumerate(by_suite.items()):
            findings.update(
                self.findings_of_suite(functions, suite=suite, name=str(number))
            )
        return findings

    def findings_of_suite(
        self, functions: Sequence[ComparedFunction], *, suite: str, name: str
    ) -> dict[str, tuple[SourceFinding, SourceFinding]]:
        """
        :param functions: The functions a suite's tests call.
        :param suite: The directory of the suite's distribution.
        :param name: What the runs are named after.
        :return: What the replays show of them.
        """
        recorded = {
            each.name: [
                call.original_arguments for call in self.recorded_calls[each.name]
            ]
            for each in functions
        }
        replay = ReplayedInputs.of(
            self.copies, name=f"replay{name}", inputs=recorded, suite=suite
        )
        replayed = {each.name: self.replay_finding(each, replay) for each in functions}
        reproduced = {
            name: [
                recorded[name][int(call.test.rpartition("#")[2])]
                for call in finding.calls
            ]
            for name, finding in replayed.items()
            if finding.calls
        }
        _, near = self.copies.base.replay(
            f"make-up{name}", inputs=reproduced, makes_inputs=True, suite=suite
        )
        made_up = ReplayedInputs.of(
            self.copies, name=f"made-up{name}", inputs=near, suite=suite
        )
        return {
            each.name: (
                replayed[each.name],
                made_up.finding(each, CallSource.MADE_UP),
            )
            for each in functions
        }

    def replay_finding(
        self, function: ComparedFunction, replay: ReplayedInputs
    ) -> SourceFinding:
        """
        :return: What replaying the recorded calls of a function shows, leaving out those
            that do something else on the base than they did in the test: their result
            depends on more than what they are given.
        """
        finding = replay.finding(function, CallSource.REPLAY)
        alone = {
            call.call.test: call
            for call in RepeatedRuns.cleaned(replay.base.run, function.name)
        }
        kept = []
        obstacles = Counter(finding.obstacles)
        for call in finding.calls:
            number = int(call.test.rpartition("#")[2])
            in_test = self.recorded_calls[function.name][number]
            differences = CallPair(in_test, alone[call.test]).outcome_differences
            if any(each.path[0] != OutcomePart.EFFECTS for each in differences):
                obstacles["does something else outside its test"] += 1
            else:
                kept.append(call)
        return replace(finding, calls=tuple(kept), obstacles=obstacles)


@dataclass(frozen=True, kw_only=True)
class ReplayedInputs:
    """
    The runs of functions called by themselves with the same inputs on both sides.
    """

    base: RepeatedRuns
    """
    The calls of the code before the change.
    """

    head: RepeatedRuns
    """
    The calls of the code after the change.
    """

    refusals: dict[str, dict[str, str]]
    """
    Why a call could not be made on one side or the other, by function and call.
    """

    @classmethod
    def of(
        cls,
        copies: CommitCopies,
        *,
        name: str,
        inputs: Mapping[str, list[dict[str, Any]]],
        suite: str,
    ) -> ReplayedInputs:
        """
        :param copies: The copies of both commits.
        :param name: What the runs are named after.
        :param inputs: The arguments of the calls of each function.
        :param suite: The distribution whose tests' classes they may be of.
        :return: The runs.
        """
        with ThreadPoolExecutor(max_workers=2) as pool:
            runs = list(
                pool.map(
                    lambda copy: copy.replay(name, inputs=inputs, suite=suite),
                    (
                        copies.base,
                        copies.base_repetition,
                        copies.head,
                        copies.head_repetition,
                    ),
                )
            )
        refusals: dict[str, dict[str, str]] = defaultdict(dict)
        for _, answers in runs:
            for function, calls in answers.items():
                refusals[function].update(
                    {call: reason for call, reason in calls if reason}
                )
        recordings = [recording for recording, _ in runs]
        return cls(
            base=RepeatedRuns(run=recordings[0], repetition=recordings[1]),
            head=RepeatedRuns(run=recordings[2], repetition=recordings[3]),
            refusals=refusals,
        )

    def finding(self, function: ComparedFunction, source: CallSource) -> SourceFinding:
        """
        :return: What the calls of a function show, leaving out the refused ones and those
            a replayed call makes itself.
        """
        refused = self.refusals.get(function.name, {})
        calls: dict[str, ComparedCall] = {}
        for call in SideComparison(
            function=function, base=self.base, head=self.head
        ).compared_calls():
            if call.test not in refused:
                calls.setdefault(call.test, call)
        return SourceFinding(
            source=source,
            calls=tuple(calls.values()),
            obstacles=Counter(refused.values()),
        )


# %% the comparison


@dataclass(frozen=True, kw_only=True)
class BehaviourDiff:
    """
    Compares what functions do before and after a change.
    """

    change: CommitRange
    """
    The commits before and after the change.
    """

    work: Path
    """
    An empty directory for the copies and what the runs write.
    """

    processes: int = 4
    """
    How many processes run at once.
    """

    search_seconds: float = 200
    """
    How long tests calling the functions are searched for by running them.
    """

    run_seconds: float = 180
    """
    How long the runs of the chosen tests may take.
    """

    runs_unchanged: bool = False
    """
    Whether functions whose code is the same are run too, to see what noise is left.
    """

    def report(self) -> BehaviourReport:
        """
        :return: What the change makes the functions do differently.
        """
        functions = FunctionComparison(files=self.change.file_versions()).functions()
        compared = tuple(
            each for each in functions if each.is_changed or self.runs_unchanged
        )
        watch = StepWatch()
        tests: tuple[str, ...] = ()
        findings: tuple[FunctionFinding, ...] = ()
        if compared:
            copies = CommitCopies.make(self.change, compared, self.work)
            watch.end_step("making four copies")
            tests = self.chosen_tests(copies, compared)
            watch.end_step("finding tests")
            base, head = self.repeated_runs(copies, tests)
            watch.end_step("running the tests on both commits")
            findings = self.findings(copies, compared, base, head)
            watch.end_step("comparing and replaying")
            self.remove(copies)
        return BehaviourReport(
            base=self.change.base_commit,
            head=self.change.head_commit,
            findings=findings,
            unchanged=tuple(each for each in functions if not each.is_changed),
            seconds=watch.seconds,
            tests=tests,
        )

    def chosen_tests(
        self, copies: CommitCopies, compared: Sequence[ComparedFunction]
    ) -> tuple[str, ...]:
        """
        :return: The tests run on both commits.
        """
        search = TestSearch(
            checkout=copies.head,
            functions=compared,
            processes=self.processes,
            seconds=self.search_seconds,
        )
        return tuple(TestChoice(recording=search.recording()).tests(compared))

    def repeated_runs(
        self, copies: CommitCopies, tests: Sequence[str]
    ) -> tuple[RepeatedRuns, RepeatedRuns]:
        """
        :return: The runs of the tests on the base, and those on the head.
        """
        files = tuple(
            dict.fromkeys(PurePosixPath(test.partition("::")[0]) for test in tests)
        )
        at_once = min(4, self.processes)
        with ThreadPoolExecutor(max_workers=at_once) as pool:
            head, head_repetition, base, base_repetition = pool.map(
                lambda copy: copy.run_tests(
                    "tests",
                    files=files,
                    tests=list(tests),
                    processes=max(1, self.processes // at_once),
                    seconds=self.run_seconds * at_once / 4,
                ),
                copies.all,
            )
        return (
            RepeatedRuns(run=base, repetition=base_repetition),
            RepeatedRuns(run=head, repetition=head_repetition),
        )

    @staticmethod
    def findings(
        copies: CommitCopies,
        compared: Sequence[ComparedFunction],
        base: RepeatedRuns,
        head: RepeatedRuns,
    ) -> tuple[FunctionFinding, ...]:
        """
        :return: What each way of getting calls shows of each function.
        """
        replays = Replays(
            copies=copies, functions=compared, recorded=(base.run, base.repetition)
        ).findings()
        return tuple(
            FunctionFinding(
                function=function,
                sources=(
                    SourceFinding(
                        source=CallSource.BOTH_RUNS,
                        calls=tuple(
                            SideComparison(
                                function=function, base=base, head=head
                            ).compared_calls()
                        ),
                    ),
                    *replays[function.name],
                ),
            )
            for function in compared
        )

    def remove(self, copies: CommitCopies) -> None:
        """
        Remove the copies and what the runs wrote.
        """
        for copy in copies.all:
            self.change.git.run(
                "worktree", "remove", GitOption.FORCE, copy.directory.as_posix()
            )
        DirectoryTree(root=self.work).remove()


@dataclass(eq=False)
class StepWatch:
    """
    Measures how long each step takes.
    """

    seconds: dict[str, float] = field(default_factory=dict)
    """
    How long each ended step took.
    """

    started: float = field(default_factory=time.monotonic)
    """
    When the running step began.
    """

    def end_step(self, name: str) -> None:
        """
        :param name: What the step did; the next one begins now.
        """
        now = time.monotonic()
        self.seconds[name] = round(now - self.started, 1)
        self.started = now
