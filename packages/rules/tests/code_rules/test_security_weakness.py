"""
Tests for :mod:`basstler.code_rules.security_weakness`: the code ruff's security rules
report.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.code_rules.ruff_rules import RuffRule, RuffRuleChecker
from basstler.code_rules.rules.security import SecurityRules
from basstler.code_rules.security_weakness import SecurityRuleLeftOut
from basstler.text_file import TextFile
from basstler_testing.constants.security import SecuritySnippet

from .marked_snippet import MarkedSnippet
from .new_repository_file import NewRepositoryFile


@pytest.fixture
def working_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    :return: An empty working directory, below which only a file's own name marks it as
        a test.
    """
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_a_weakness_is_reported_and_the_safe_way_is_not(working_directory):
    """
    A program started without a shell and a setting named for a token are no weakness.
    """
    snippet = MarkedSnippet(
        path=NewRepositoryFile(source=SecuritySnippet.WEAKNESSES).stage_into(
            directory=working_directory
        )
    )

    assert snippet.marked_lines != []
    assert (
        snippet.reported_lines(checker=SecurityRules.NO_KNOWN_WEAKNESSES.checker)
        == snippet.marked_lines
    )


def test_a_test_is_free_to_hold_a_weakness(working_directory):
    """
    The module is the one reported outside the tests, under a test's name.
    """
    path = NewRepositoryFile(
        source=SecuritySnippet.WEAKNESSES, name="test_module.py"
    ).stage_into(directory=working_directory)

    assert list(SecurityRules.NO_KNOWN_WEAKNESSES.checker.violations(path=path)) == []


def test_a_file_ruff_cannot_read_has_no_weakness(working_directory):
    """
    Ruff reports a syntax error beside what its rules find.
    """
    path = working_directory / "module.py"
    TextFile(path=path).write(text="def unfinished(:\n")

    checker = SecurityRules.NO_KNOWN_WEAKNESSES.checker
    assert checker.find_diagnostics(path=path) != []
    assert list(checker.violations(path=path)) == []


@pytest.mark.parametrize("left_out", SecurityRuleLeftOut)
def test_the_rule_names_what_it_leaves_out(left_out: SecurityRuleLeftOut):
    """
    A reader of the rule sees which of ruff's rules do not hold.
    """
    assert left_out in SecurityRules.NO_KNOWN_WEAKNESSES.statement


def test_ruff_knows_every_rule_left_out(working_directory):
    """
    Ruff exits with an error for a code it does not know.
    """
    path = NewRepositoryFile(source=SecuritySnippet.WEAKNESSES).stage_into(
        directory=working_directory
    )

    checker = RuffRuleChecker(lint_rules=(RuffRule.ASSERT, *SecurityRuleLeftOut))
    assert checker.find_diagnostics(path=path) != []
