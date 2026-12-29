"""
Tests for :mod:`basstler.code_rules.nested_main_work`: the conditions it reports.
"""

from __future__ import annotations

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
