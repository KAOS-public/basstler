"""
The claims about one change, as the document written and shown.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

# %% claims about tests


class TestClaimKind(StrEnum):
    """
    What running one test on both commits shows.
    """

    __test__ = False

    WEAKENED = "Weakened"
    """
    The change makes the test check less, or expect something else.
    """

    FIXED = "Fixed"
    """
    It fails on the base on its own assertion and passes on the head.
    """

    CRASHED_BEFORE = "Crashed before"
    """
    The base's code raises an error in it, and it passes on the head.
    """

    NEW = "New"
    """
    It needs something the base does not have.
    """

    KEPT = "Kept"
    """
    It passes on both and runs a changed line.
    """

    NOT_TOUCHED = "Not touched"
    """
    It passes on both and runs no changed line of Python.
    """

    UNSETTLED = "Unsettled"
    """
    It did not end the same way twice, or its base run cannot be read.
    """

    FAILING = "Failing"
    """
    It fails on the head.
    """


@dataclass(frozen=True, kw_only=True)
class TestClaim:
    """
    What the runs of one test function show.
    """

    __test__ = False

    test: str
    """
    The test's identifier, without its parameters.
    """

    kind: TestClaimKind
    """
    What they show.
    """

    reason: str
    """
    Why, in one sentence.
    """

    change: str
    """
    Whether the change adds, edits, removes or leaves the test.
    """

    assertion: str = ""
    """
    The line of the test that fails on the base.
    """

    failing_value: str = ""
    """
    What the failure on the base says.
    """

    cases: int = 1
    """
    How many of its cases show this.
    """

    all_cases: int = 1
    """
    How many cases it has.
    """

    functions: tuple[str, ...] = ()
    """
    The changed functions it runs, each behind its file.
    """

    details: tuple[str, ...] = ()
    """
    The checks lost or the skips gained, as code.
    """


# %% claims about the code


class BreakVerdict(StrEnum):
    """
    What the tests make of one deliberate break.
    """

    NOTICED = "Held"
    """
    A test fails with the break.
    """

    UNNOTICED = "Not held"
    """
    Every test that runs the broken line still passes.
    """

    OLD_CODE_PASSES = "Old code passes"
    """
    An edit was undone and every test still passes: right for a rewrite, a gap for a fix.
    """

    NOT_RUN = "Not run"
    """
    No test runs the line.
    """

    UNSETTLED = "Unsettled"
    """
    Nothing failed, but not every test that could notice was run.
    """

    UNTRIED = "Not tried"
    """
    The time was up.
    """


@dataclass(frozen=True, kw_only=True)
class BreakResult:
    """
    One deliberate break, and whether a test noticed.
    """

    path: str
    """
    The file broken.
    """

    line: int
    """
    The head's line where the break starts.
    """

    function: str
    """
    The function or class broken, empty outside any.
    """

    kind: str
    """
    What the break does, in words.
    """

    original: str
    """
    The code replaced.
    """

    replacement: str
    """
    The code put there.
    """

    ways: tuple[str, ...]
    """
    The ways of choosing that make this break.
    """

    verdict: BreakVerdict
    """
    What the tests make of it.
    """

    noticed_by: str = ""
    """
    The first test that failed.
    """

    tests: int = 0
    """
    How many tests ran against it, or could have when one noticed.
    """

    seconds: float = 0.0
    """
    How long trying it took.
    """

    diff: str = ""
    """
    The break as a diff.
    """


@dataclass(frozen=True, kw_only=True)
class FunctionClaim:
    """
    What the tests hold of one changed function.
    """

    path: str
    """
    Its file.
    """

    function: str
    """
    Its qualified name, empty for the code outside functions.
    """

    is_new: bool
    """
    Whether the change adds it.
    """

    first_line: int
    """
    Its first line in the head.
    """

    tests: tuple[str, ...]
    """
    The tests that run a changed line of it.
    """

    lines_not_run: tuple[int, ...]
    """
    Its changed lines holding code that no test runs.
    """

    breaks: tuple[BreakResult, ...]
    """
    What was broken in it.
    """


# %% the whole


@dataclass(frozen=True, kw_only=True)
class ClaimsDocument:
    """
    Everything the runs show about one change.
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

    way: str
    """
    How the breaks were chosen.
    """

    tests: tuple[TestClaim, ...]
    """
    What each test shows.
    """

    functions: tuple[FunctionClaim, ...]
    """
    What the tests hold of each changed function.
    """

    test_files_left_out: tuple[str, ...]
    """
    The test files that import changed code and were not run, as the time was up.
    """

    tests_skipped: int
    """
    How many tests were skipped where this ran.
    """

    unbroken_files: tuple[str, ...]
    """
    The changed files that are not Python, which nothing here breaks.
    """

    seconds: dict[str, float]
    """
    How long each step took.
    """
