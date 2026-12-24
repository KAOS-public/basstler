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
    In a function, an asynchronous one and a loop, and before an ``else`` that raises.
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


# %% a comment a tool reads


def test_a_condition_with_a_comment_for_a_tool_is_reported_without_a_fix():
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
    ]
    assert [
        violation.description.endswith(f"`{CodeRulesCommand.FIX.invocation}` leaves it")
        for violation in checker.violations(path=path)
    ] == [True, True]


def test_the_fix_leaves_a_condition_with_a_comment_for_a_tool_as_it_is():
    """
    Negating the condition would have the tool apply the comment to other code.
    """
    source_file = EditablePythonSourceFile(
        path=NestedMainWorkSnippet.COMMENTED_FOR_TOOLS
    )
    fixed = SourceFixer(checkers=(NestedMainWorkChecker(),)).fix_module(
        source_file=source_file
    )
    assert fixed.result.code == source_file.read()
