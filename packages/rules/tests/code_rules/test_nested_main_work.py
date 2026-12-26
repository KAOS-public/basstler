"""
Tests for :mod:`basstler.code_rules.nested_main_work`: the conditions it reports and
what its fix leaves.
"""

from __future__ import annotations

from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_rules.commands import CodeRulesCommand
from basstler.code_rules.fixes import SourceFixer
from basstler.code_rules.nested_main_work import NestedMainWorkChecker

from basstler_testing.constants.paths import NestedMainWorkSnippet

from .marked_snippet import MarkedSnippet

# %% what is reported


def test_a_condition_holding_the_main_work_is_reported():
    """
    In a function, an asynchronous one and a loop, and before an ``else`` that raises,
    in a class body too.
    """
    snippet = MarkedSnippet(path=NestedMainWorkSnippet.NESTED)
    assert snippet.reported_lines(checker=NestedMainWorkChecker()) == (
        snippet.marked_lines
    )


def test_a_condition_that_leaving_early_would_not_improve_is_left_alone():
    """
    Each function of the snippet says why its condition stays.
    """
    snippet = MarkedSnippet(path=NestedMainWorkSnippet.LEFT_ALONE)
    assert snippet.reported_code(checker=NestedMainWorkChecker()) == []


# %% what the fix leaves


def test_a_condition_the_fix_leaves_is_reported_without_it():
    """
    The report does not promise the fix.
    """
    checker = NestedMainWorkChecker()
    path = NestedMainWorkSnippet.COMMENTED_FOR_TOOLS
    assert [
        code.splitlines()[0]
        for code in MarkedSnippet(path=path).reported_code(checker=checker)
    ] == [
        "if orders:  # pragma: no cover",
        "if orders.are_open:  # type: ignore[attr-defined]",
        "if orders:  # rare  # pragma: no cover",
        "if orders:",
        "if orders:",
    ]
    assert [
        violation.description.endswith(f"`{CodeRulesCommand.FIX.invocation}` leaves it")
        for violation in checker.violations(path=path)
    ] == [True] * 5


def test_the_fix_leaves_those_conditions_as_they_are():
    """
    Changing one would move a comment a tool reads, or put a use of a global name before
    its declaration.
    """
    source_file = EditablePythonSourceFile(
        path=NestedMainWorkSnippet.COMMENTED_FOR_TOOLS
    )
    fixed = SourceFixer(checkers=(NestedMainWorkChecker(),)).fix_module(
        source_file=source_file
    )
    assert fixed.result.code == source_file.read()
