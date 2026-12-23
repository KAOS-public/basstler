"""
Running a change's tests on both its commits and breaking its lines, step by step.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import dataclass, field, replace
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.claims.break_trial import BreakTrial, ChosenBreak
from basstler.claims.breaks import BreakChoice
from basstler.claims.document import (
    BreakResult,
    ClaimsDocument,
    FunctionClaim,
)
from basstler.claims.import_graph import ImportGraph
from basstler.claims.source_change import ChangedCode, SourceChange
from basstler.claims.suite_run import (
    CodeLine,
    ProbeSettings,
    SuiteCheckout,
    SuiteResult,
    TestFiles,
)
from basstler.claims.test_change import TestChange
from basstler.claims.test_claims import ComparedRuns, TestClaims
from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange
from basstler.git.worktree import ScratchWorktree

RECORDING_SHARE = 0.25
"""
The part of the time in which test files may start to run at the head.
"""

COMPARING_SHARE = 0.15
"""
The part of the time in which tests the change leaves alone may start to run on the
base.
"""

FURTHER_SHARE = 1 / 3
"""
The part of the time added to try the breaks only the further ways make.
"""

# %% time


class Step(StrEnum):
    """
    The steps timed.
    """

    INSTALL = "copies and environments"
    RECORD = "tests at the head"
    COMPARE = "tests on the base"
    FIRST_BREAKS = "breaks"
    FURTHER_BREAKS = "breaks only the further ways make"


@dataclass(kw_only=True)
class StepTimes:
    """
    How long each step took, added as it ends.
    """

    started: float = field(default_factory=time.monotonic)
    """
    When the current step started.
    """

    seconds: dict[str, float] = field(default_factory=dict)
    """
    The time of each step that ended.
    """

    def end(self, *, step: Step) -> None:
        """
        Note that *step* ended now and the next one starts.
        """
        now = time.monotonic()
        self.seconds[step] = round(now - self.started, 1)
        self.started = now


# %% the investigation


@dataclass(frozen=True, kw_only=True)
class Investigation:
    """
    Everything run to say what a change's tests prove.
    """

    git: GitCommandRunner
    """
    The repository holding both commits.
    """

    title: str
    """
    What the change is called.
    """

    base: str
    """
    The base commit.
    """

    head: str
    """
    The head commit.
    """

    ways: tuple[BreakChoice, ...] = (BreakChoice.CHOSEN,)
    """
    The ways of choosing the breaks tried: those of the first way before those only the
    others make.
    """

    minutes: float = 9.0
    """
    How long the whole may take before the breaks left are not tried.
    """

    processes: int = field(default_factory=lambda: os.cpu_count() or 1)
    """
    How many test processes run at once.
    """

    checkout_type: type[SuiteCheckout] = SuiteCheckout
    """
    How a copy of a commit is made ready to run its tests.
    """

    report: Callable[[str], None] = field(default=lambda text: None)
    """
    What is told as each step ends.
    """

    @cached_property
    def change(self) -> SourceChange:
        """
        The files changed.
        """
        return SourceChange(
            versions=CommitRange(
                git=self.git, base_commit=self.base, head_commit=self.head
            ).file_versions()
        )

    @cached_property
    def test_change(self) -> TestChange:
        """
        The tests changed.
        """
        return TestChange(change=self.change)

    def document(self) -> ClaimsDocument:
        """
        Run everything, in copies removed afterwards.

        :return: What it shows.
        """
        with ExitStack() as copies:
            return self.document_from(copies=copies)

    def document_from(self, *, copies: ExitStack) -> ClaimsDocument:
        """
        :param copies: What removes the copies once the document is made.
        :return: What the runs show.
        """
        started = time.monotonic()
        times = StepTimes()
        heads, base = self.installed(copies=copies)
        times.end(step=Step.INSTALL)
        graph = ImportGraph(root=heads[0].root)
        recorded = heads[0].run(
            paths=self.files_to_record(graph=graph),
            settings=ProbeSettings(
                recorded_files=tuple(code.path for code in self.change.code)
            ),
            processes=self.processes,
            seconds_to_start=self.minutes * 60 * RECORDING_SHARE,
        )
        times.end(step=Step.RECORD)
        self.report(f"{len(recorded.endings)} tests ran at the head")
        runs = self.compared(recorded=recorded, heads=heads, base=base)
        claims = TestClaims(
            change=self.test_change,
            runs=runs,
            head_root=heads[0].root,
            functions_by_line=self.functions_by_line,
        ).all()
        times.end(step=Step.COMPARE)
        breaks = ChosenBreak.all_of(files=self.change.code, ways=self.ways)
        self.report(f"{len(claims)} claims about tests; {len(breaks)} breaks to try")
        trial = BreakTrial(
            checkouts=heads,
            recorded=recorded,
            importer_distances={
                code.path: graph.distances(paths=(code.path,))
                for code in self.change.code
            },
            touched_tests=frozenset(
                one.identifier for one in self.test_change.added_or_edited
            ),
            deadline=started + self.minutes * 60,
        )
        results = trial.results(
            breaks=tuple(one for one in breaks if self.ways[0] in one.ways)
        )
        times.end(step=Step.FIRST_BREAKS)
        if len(self.ways) > 1:
            results += replace(
                trial,
                deadline=time.monotonic() + self.minutes * 60 * FURTHER_SHARE,
                first_position=len(results),
            ).results(
                breaks=tuple(one for one in breaks if self.ways[0] not in one.ways)
            )
            times.end(step=Step.FURTHER_BREAKS)
        return ClaimsDocument(
            title=self.title,
            base=self.base,
            head=self.head,
            way=" and ".join(way.value for way in self.ways),
            tests=claims,
            functions=tuple(self.function_claims(recorded=recorded, breaks=results)),
            test_files_left_out=tuple(map(str, recorded.files_left_out)),
            tests_skipped=sum(
                ending.outcome == "skipped" for ending in recorded.endings.values()
            ),
            unbroken_files=tuple(map(str, self.change.other_files)),
            seconds={
                **times.seconds,
                "all": round(time.monotonic() - started, 1),
            },
        )

    # %% the copies

    def installed(
        self, *, copies: ExitStack
    ) -> tuple[tuple[SuiteCheckout, ...], SuiteCheckout]:
        """
        :return: A copy of the head for each process, and one of the base, ready to run
            their tests.
        """
        commits = (*(self.head for _ in range(self.processes)), self.base)
        checkouts = []
        for commit in commits:
            copy = copies.enter_context(ScratchWorktree.added_to(git=self.git))
            copy.run("checkout", GitOption.QUIET, GitOption.DETACH, commit)
            checkouts.append(self.checkout_type(git=copy))
        with ThreadPoolExecutor(max_workers=self.processes) as pool:
            list(pool.map(lambda checkout: checkout.install(), checkouts))
        *heads, base = checkouts
        return tuple(heads), base

    # %% the tests

    def files_to_record(self, *, graph: ImportGraph) -> tuple[PurePosixPath, ...]:
        """
        :return: The test files changed, then every one that imports a changed file,
            the fewest imports away first.
        """
        changed = [
            version.path
            for version in self.change.test_files
            if version.path in graph.tests
        ]
        reached = graph.distances(paths=[code.path for code in self.change.code])
        return (
            *changed,
            *sorted(
                (
                    path
                    for path in graph.tests
                    if path in reached and path not in changed
                ),
                key=lambda path: (reached[path], path),
            ),
        )

    @cached_property
    def functions_by_line(self) -> dict[CodeLine, str]:
        """
        The function around each changed line, behind its file.
        """
        found = {}
        for code in self.change.code:
            for number in self.shown_lines(code=code):
                definition = code.head.definition_at(line=number)
                name = definition.qualified_name if definition else ""
                found[CodeLine(path=code.path, number=number)] = f"{code.path}::{name}"
        return found

    @staticmethod
    def shown_lines(*, code: ChangedCode) -> frozenset[int]:
        """
        :return: The changed lines, and the ones around those only removed.
        """
        return code.changed_lines | {
            line
            for hunk in code.hunks
            if not hunk.head_lines
            for line in (hunk.head_lines.start - 1, hunk.head_lines.start)
        }

    def compared(
        self,
        *,
        recorded: SuiteResult,
        heads: tuple[SuiteCheckout, ...],
        base: SuiteCheckout,
    ) -> ComparedRuns:
        """
        :param recorded: How the head's tests ended at the head.
        :return: The runs on both commits of the tests the change touches.
        """
        touched = {one.identifier for one in self.test_change.functions}
        running = {
            test
            for line in self.functions_by_line
            for test in recorded.tests_by_line.get(line, ())
        }
        mine = {case for case in recorded.endings if case.partition("[")[0] in touched}
        base_files = [
            TestFiles.file_of(test=test)
            for test in (*sorted(touched), *sorted(running))
        ]
        # The base's own tests, then the head's in the same copy.
        touched_alone = ProbeSettings(
            selected_tests=frozenset(touched), allows_missing_names=True
        )
        kept = ProbeSettings(selected_tests=frozenset(running | touched))
        edited_files = {
            TestFiles.file_of(test=one.identifier)
            for one in self.test_change.functions
            if one.base
        }
        half = max(self.processes // 2, 1)
        with ThreadPoolExecutor(max_workers=2) as pool:
            on_base = pool.submit(
                base.run,
                paths=base_files,
                settings=kept,
                processes=max(self.processes - 1, 1),
                seconds_to_start=self.minutes * 60 * COMPARING_SHARE,
            )
            on_head = pool.submit(
                self.base_tests_on,
                head=heads[1 % len(heads)],
                paths=edited_files,
                settings=touched_alone,
                processes=1,
            )
            base_result, base_on_head = on_base.result(), on_head.result()
        base.take_tests_of(commit=self.head)
        head_on_base = base.run(
            paths={TestFiles.file_of(test=test) for test in touched},
            settings=touched_alone,
            processes=self.processes,
        )
        failing = {
            case
            for case in (*running, *mine)
            if (
                case in head_on_base.endings
                and head_on_base.endings[case].failed
                or case not in mine
                and case in base_result.endings
                and base_result.endings[case].failed
            )
        }
        again = replace(kept, selected_tests=frozenset(failing))
        failing_files = {TestFiles.file_of(test=test) for test in failing}
        with ThreadPoolExecutor(max_workers=2) as pool:
            base_again = pool.submit(
                base.run,
                paths=failing_files,
                settings=replace(again, allows_missing_names=True),
                processes=half,
            )
            head_again = pool.submit(
                heads[0].run, paths=failing_files, settings=again, processes=half
            )
            return ComparedRuns(
                head=recorded,
                head_again=head_again.result(),
                base=base_result,
                head_tests_on_base=head_on_base,
                failing_on_base_again=base_again.result(),
                base_tests_on_head=base_on_head,
            )

    def base_tests_on(
        self,
        *,
        head: SuiteCheckout,
        paths: set[PurePosixPath],
        settings: ProbeSettings,
        processes: int,
    ) -> SuiteResult:
        """
        :return: How the base's version of the tests in *paths* end on the head's code.
        """
        if not paths:
            return SuiteResult(endings={})
        head.take_tests_of(commit=self.base)
        result = head.run(paths=paths, settings=settings, processes=processes)
        head.restore()
        return result

    # %% the functions

    def function_claims(
        self, *, recorded: SuiteResult, breaks: tuple[BreakResult, ...]
    ) -> Iterator[FunctionClaim]:
        """
        :return: What the tests hold of each changed function, and of each file's code
            outside them.
        """
        for code in self.change.code:
            path = code.path.as_posix()
            before = code.base.functions if code.base else {}
            changed = {one.qualified_name for one in code.changed_functions}
            broken = {one.function for one in breaks if one.path == path}
            for name in sorted(changed | broken):
                definition = next(
                    (
                        one
                        for one in code.head.definitions
                        if one.qualified_name == name
                    ),
                    None,
                )
                places = [
                    line
                    for line, function in self.functions_by_line.items()
                    if function == f"{path}::{name}"
                ]
                tests = {
                    test.partition("[")[0]
                    for line in places
                    for test in recorded.tests_by_line.get(line, ())
                }
                own = tuple(
                    one for one in breaks if (one.path, one.function) == (path, name)
                )
                yield FunctionClaim(
                    path=path,
                    function=name,
                    is_new=name not in before,
                    first_line=definition.first_line if definition else 1,
                    tests=tuple(sorted(tests)),
                    lines_not_run=tuple(
                        sorted(
                            line.number
                            for line in places
                            if line.number in code.statement_lines
                            and line not in recorded.tests_by_line
                            and line not in recorded.loaded_lines
                        )
                    ),
                    breaks=tuple(sorted(own, key=lambda one: one.line)),
                )
