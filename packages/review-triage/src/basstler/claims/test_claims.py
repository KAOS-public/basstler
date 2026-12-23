"""
Deriving what each test shows from how it ends on both commits.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from pathlib import Path, PurePosixPath

from basstler.claims.document import TestClaim, TestClaimKind
from basstler.claims.suite_run import CodeLine, Failure, SuiteResult, TestEnding
from basstler.claims.test_change import TestChange, TestFunctionChange
from basstler.text_file import TextFile

# %% reading a failure on the base


class AbsenceText(StrEnum):
    """
    Words by which a command, a module or a parameter says it does not know something.
    """

    MODULE = "No module named"
    COMMAND = "Unknown command"
    OPTION = "Unknown option"
    ARGUMENT = "unexpected keyword argument"
    MISSING_ARGUMENT = "required keyword-only argument"
    MISSING_POSITIONAL = "required positional argument"
    POSITIONAL = "positional arguments but"
    FIXTURE = "fixture '"
    FILE = "No such file or directory"
    IMPORT = "cannot import name"
    ATTRIBUTE = "has no attribute"

    @classmethod
    def said_by(cls, *, failure: Failure) -> tuple[AbsenceText, ...]:
        """
        :return: The words that mean an absence in *failure*; an assertion only shows
            them when a program it compares the output of says so.
        """
        if failure.is_own_expectation:
            return cls.MODULE, cls.COMMAND, cls.OPTION
        return tuple(cls)


@dataclass(frozen=True, kw_only=True)
class BaseFailure:
    """
    A test's failure on the base's code, read as a kind of claim.
    """

    ending: TestEnding | None
    """
    How the test ended there, ``None`` when it was not even found.
    """

    @property
    def failure(self) -> Failure | None:
        """
        Why it failed.
        """
        return self.ending.failure if self.ending else None

    @property
    def absence(self) -> str:
        """
        What the test needs and the base lacks, empty when it lacks nothing.
        """
        if self.ending is None:
            return "the test cannot be found there"
        if self.ending.outcome == "not loaded":
            return "the test's file cannot load there"
        failure = self.failure
        if failure is None:
            return ""
        if failure.missing_name and "NoneType" not in failure.message:
            return f"`{failure.missing_name}` does not exist there"
        for word in AbsenceText.said_by(failure=failure):
            if word in failure.message and "NoneType" not in failure.message:
                line = next(
                    line for line in failure.message.splitlines() if word in line
                )
                return line.strip()[:200]
        return ""

    @property
    def kind(self) -> TestClaimKind:
        """
        What the failure shows, given that the test passes on the head.
        """
        if self.absence:
            return TestClaimKind.NEW
        if self.failure is None:
            return TestClaimKind.UNSETTLED
        if self.failure.is_own_expectation:
            return TestClaimKind.FIXED
        if self.failure.is_raised_in_test:
            return TestClaimKind.NEW
        return TestClaimKind.CRASHED_BEFORE


# %% the runs a claim rests on


@dataclass(frozen=True, kw_only=True)
class ComparedRuns:
    """
    The runs of the tests a change touches on both commits.
    """

    head: SuiteResult
    """
    The head's tests on the head.
    """

    head_again: SuiteResult
    """
    Those failing on the base, on the head a second time.
    """

    base: SuiteResult
    """
    The base's tests on the base.
    """

    head_tests_on_base: SuiteResult
    """
    The head's version of the added and edited tests on the base's code.
    """

    failing_on_base_again: SuiteResult
    """
    Those failing on the base, there a second time.
    """

    base_tests_on_head: SuiteResult
    """
    The base's version of the edited and removed tests on the head's code.
    """


@dataclass(frozen=True, kw_only=True)
class TestClaims:
    """
    Derives a claim for every test a change touches.
    """

    __test__ = False

    change: TestChange
    """
    The test functions the change touches.
    """

    runs: ComparedRuns
    """
    How the tests ended.
    """

    head_root: Path
    """
    A copy of the head, to show the failing assertion from.
    """

    functions_by_line: Mapping[CodeLine, str]
    """
    The changed function each changed line belongs to, each behind its file.
    """

    cases_by_test: dict[str, list[str]] = field(default_factory=dict)
    """
    The cases of each test function of the head, filled by :meth:`all`.
    """

    @cached_property
    def changes(self) -> dict[str, TestFunctionChange]:
        """
        The change of each test function, by its identifier.
        """
        return {one.identifier: one for one in self.change.functions}

    @cached_property
    def functions_by_test(self) -> dict[str, frozenset[str]]:
        """
        The changed functions each case runs.
        """
        found: dict[str, set[str]] = {}
        for line, function in self.functions_by_line.items():
            for test in self.runs.head.tests_by_line.get(line, ()):
                found.setdefault(test, set()).add(function)
        return {test: frozenset(functions) for test, functions in found.items()}

    def all(self) -> tuple[TestClaim, ...]:
        """
        :return: The claim of each test added, edited or removed, or running a changed
            line.
        """
        for case in self.runs.head.endings:
            test = case.partition("[")[0]
            if test in self.changes or case in self.functions_by_test:
                self.cases_by_test.setdefault(test, []).append(case)
        claims = [
            self.claim_of(test=test, cases=cases)
            for test, cases in self.cases_by_test.items()
        ]
        removed = [self.removal(change=one) for one in self.change.removed]
        order = list(TestClaimKind)
        return tuple(
            sorted(
                (claim for claim in (*claims, *removed) if claim),
                key=lambda claim: (order.index(claim.kind), claim.test),
            )
        )

    # %% one test

    def claim_of(self, *, test: str, cases: list[str]) -> TestClaim:
        """
        :return: The claim of one test function from all its cases.
        """
        change = self.changes.get(test)
        by_kind: dict[TestClaimKind, list[str]] = {}
        for case in cases:
            by_kind.setdefault(self.kind_of(case=case, change=change), []).append(case)
        weakening = self.weakening(change=change)
        kind = next(kind for kind in TestClaimKind if kind in by_kind)
        shown = by_kind[kind][0]
        failure = self.base_ending(case=shown, change=change)
        reasons = {
            TestClaimKind.FIXED: "Fails on the base on its own assertion, passes on "
            "the head.",
            TestClaimKind.CRASHED_BEFORE: "The base's code raises an error in it; it "
            "passes on the head.",
            TestClaimKind.NEW: "Cannot run on the base: "
            f"{BaseFailure(ending=failure).absence or 'it stops before its check'}.",
            TestClaimKind.KEPT: "Passes on both, and runs changed lines.",
            TestClaimKind.NOT_TOUCHED: "Passes on both, and runs no changed line of "
            "Python.",
            TestClaimKind.UNSETTLED: "Did not end the same way when run "
            "again, or did not run on the base in time.",
            TestClaimKind.FAILING: "Does not pass on the head here.",
            TestClaimKind.WEAKENED: "",
        }
        fails_on_base = kind in (TestClaimKind.FIXED, TestClaimKind.CRASHED_BEFORE)
        details = weakening[1] if weakening else ()
        return TestClaim(
            test=test,
            kind=TestClaimKind.WEAKENED if weakening else kind,
            reason=weakening[0] if weakening else reasons[kind],
            change="unchanged"
            if change is None
            else "edited"
            if change.base
            else "added",
            assertion=self.failing_line(failure=failure.failure)
            if failure and failure.failure and fails_on_base
            else "",
            failing_value=failure.failure.message
            if failure and failure.failure and fails_on_base
            else "",
            cases=len(by_kind[kind]),
            all_cases=len(cases),
            functions=tuple(
                sorted(
                    {
                        function
                        for case in cases
                        for function in self.functions_by_test.get(case, ())
                    }
                )
            ),
            details=details,
        )

    def base_ending(
        self, *, case: str, change: TestFunctionChange | None
    ) -> TestEnding | None:
        """
        :return: How *case* ended on the base's code: the head's version of it when the
            change adds or edits it.
        """
        if change is None and case in self.runs.base.endings:
            return self.runs.base.endings[case]
        run = self.runs.head_tests_on_base
        return run.endings.get(case) or run.endings.get(case.partition("::")[0])

    def kind_of(
        self, *, case: str, change: TestFunctionChange | None
    ) -> TestClaimKind:
        """
        :return: What the runs of one case show.
        """
        if not self.runs.head.endings[case].passed:
            return TestClaimKind.FAILING
        ending = self.base_ending(case=case, change=change)
        if ending and ending.passed:
            return (
                TestClaimKind.KEPT
                if case in self.functions_by_test
                else TestClaimKind.NOT_TOUCHED
            )
        if change is None and ending is None:
            return TestClaimKind.UNSETTLED
        kind = BaseFailure(ending=ending).kind
        if kind not in (TestClaimKind.FIXED, TestClaimKind.CRASHED_BEFORE):
            return kind
        again = self.runs.failing_on_base_again.endings.get(case)
        head_again = self.runs.head_again.endings.get(case)
        agrees = (
            again is not None
            and BaseFailure(ending=again).kind is kind
            and head_again is not None
            and head_again.passed
        )
        return kind if agrees else TestClaimKind.UNSETTLED

    def failing_line(self, *, failure: Failure) -> str:
        """
        :return: The line of the head's tests that fails, as written.
        """
        path = self.head_root / PurePosixPath(failure.test_path)
        if not failure.test_line or not path.is_file():
            return ""
        lines = TextFile(path=path).read().splitlines()
        return "\n".join(lines[failure.test_line - 1 : failure.test_line]).strip()

    # %% weakening

    def weakening(
        self, *, change: TestFunctionChange | None
    ) -> tuple[str, tuple[str, ...]] | None:
        """
        :return: How the change makes an edited test check less, with the code that says
            so, ``None`` when it does not.
        """
        if change is None or change.base is None:
            return None
        if change.gained_skips:
            return "It gained a skip.", change.gained_skips
        turned = [
            (case, ending)
            for case, ending in self.runs.base_tests_on_head.endings.items()
            if case.partition("[")[0] == change.identifier
            and self.runs.base.endings.get(case, ending).passed
            and ending.failure
            and ending.failure.is_own_expectation
            and not BaseFailure(ending=ending).absence
        ]
        if turned:
            failure = turned[0][1].failure
            return (
                "What it expects changed together with the code: the base's copy "
                "passes on the base and fails on the head.",
                (failure.message if failure else "",),
            )
        if change.lost_checks:
            return "It makes fewer checks than before.", change.lost_checks
        return None

    def removal(self, *, change: TestFunctionChange) -> TestClaim | None:
        """
        :return: The claim of a removed test that the head's code would still pass,
            ``None`` when what it tests is gone too.
        """
        endings = [
            ending
            for case, ending in self.runs.base_tests_on_head.endings.items()
            if case.partition("[")[0] == change.identifier
        ]
        if not any(ending.passed for ending in endings):
            return None
        return TestClaim(
            test=change.identifier,
            kind=TestClaimKind.WEAKENED,
            reason="It was removed, though its base's copy still passes on the head.",
            change="removed",
            cases=len(endings),
            all_cases=len(endings),
        )
