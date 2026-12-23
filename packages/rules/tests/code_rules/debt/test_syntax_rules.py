"""
Tests for the checkers of rules one file's syntax tree decides.
"""

from __future__ import annotations

import pytest

from basstler.code_rules.debt.syntax_rules import (
    GetattrChecker,
    MissingSectionsChecker,
    TryExceptChecker,
    UnfrozenDataclassChecker,
)
from basstler.text_file import TextFile

from basstler_testing.constants.paths import SyntaxRuleSnippet

# %% what each checker finds


@pytest.mark.parametrize(
    ("checker", "found_lines"),
    [
        (TryExceptChecker(), ["    try:"]),
        (GetattrChecker(), ['    return getattr(owner, "size")']),
        (UnfrozenDataclassChecker(), ["class NeverChanges(ABC):"]),
        (MissingSectionsChecker(), ['"""']),
    ],
    ids=lambda value: type(value).__name__,
)
def test_only_the_code_breaking_the_rule_is_found(checker, found_lines):
    """
    The file holds code keeping each rule beside the code breaking it.
    """
    lines = TextFile(path=SyntaxRuleSnippet.MIXED).read().splitlines()

    assert [
        lines[violation.first_line - 1]
        for violation in checker.violations(path=SyntaxRuleSnippet.MIXED)
    ] == found_lines


@pytest.mark.parametrize(
    "snippet", [SyntaxRuleSnippet.DIVIDED, SyntaxRuleSnippet.SINGLE]
)
def test_a_divided_file_and_one_with_nothing_to_divide_need_no_section(snippet):
    """
    A header, or a single definition, is enough.
    """
    assert list(MissingSectionsChecker().violations(path=snippet)) == []
