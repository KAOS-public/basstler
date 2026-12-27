"""
Tests for :mod:`basstler.code_rules.module_level_constant`: the constants it reports.
"""

from __future__ import annotations

from basstler.code_rules.module_level_constant import ModuleLevelConstantChecker
from basstler_testing.constants.paths import ModuleLevelConstantSnippet

from .marked_snippet import MarkedSnippet

# %% constants at module level


def test_every_constant_at_module_level_is_reported_over_all_of_its_lines():
    """
    Private and annotated constants, several declared at once and those declared under a
    condition are all reported.
    """
    snippet = MarkedSnippet(path=ModuleLevelConstantSnippet.CONSTANTS)

    assert snippet.reported_code(checker=ModuleLevelConstantChecker()) == [
        "RETRY_LIMIT = 3  # violation",
        '_NAMES: tuple[str, ...] = (  # violation\n    "first",\n    "second",\n)',
        "LOWEST, HIGHEST = 0, 9  # violation",
        r'LINE_END = "\r\n"  # violation',
        r'LINE_END = "\n"  # violation',
    ]


def test_types_loggers_and_enum_members_are_not_reported():
    """
    Type variables, new types and type aliases have to be declared at module level, and
    a name in a class is not declared there.
    """
    snippet = MarkedSnippet(path=ModuleLevelConstantSnippet.OTHER_DECLARATIONS)

    assert snippet.reported_code(checker=ModuleLevelConstantChecker()) == []
