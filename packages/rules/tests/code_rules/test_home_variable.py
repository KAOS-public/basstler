"""
Tests for :mod:`basstler.code_rules.home_variable`: reporting tests that move the home
directory by setting ``HOME``, which :meth:`pathlib.Path.home` ignores on Windows.
"""

from __future__ import annotations

from basstler.code_rules.checker import CheckerSuite
from basstler.code_rules.home_variable import HomeVariableChecker
from basstler_testing.constants.paths import HomeVariableSnippet

from .marked_snippet import MarkedSnippet

# %% settings of HOME


def test_every_setenv_of_home_is_reported():
    """
    Each call is reported, however its name is quoted.
    """
    snippet = MarkedSnippet(path=HomeVariableSnippet.SETS_HOME)
    assert snippet.reported_lines(checker=HomeVariableChecker()) == snippet.marked_lines


def test_every_other_setting_of_home_is_reported():
    """
    ``HOME`` set in the environment itself, or under the enumeration's name for it, is
    ignored on Windows just the same.
    """
    snippet = MarkedSnippet(path=HomeVariableSnippet.SETS_HOME_IN_ENVIRONMENT)
    assert snippet.reported_lines(checker=HomeVariableChecker()) == snippet.marked_lines


def test_a_setenv_of_another_variable_is_not_reported():
    """
    Only ``HOME`` itself is reported, never a variable whose name merely holds it.
    """
    snippet = MarkedSnippet(path=HomeVariableSnippet.OTHER_VARIABLES)
    assert snippet.reported_lines(checker=HomeVariableChecker()) == snippet.marked_lines


# %% this repository


def test_no_code_in_the_repository_moves_the_home_directory_by_setting_home(
    repository_sources,
):
    """
    Every test that moves the home directory patches :meth:`pathlib.Path.home`, so it
    moves on Windows too.
    """
    violations = CheckerSuite(checkers=(HomeVariableChecker(),)).violations(
        paths=repository_sources
    )
    assert [violation.render() for violation in violations] == []
