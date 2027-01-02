"""
Tests for :mod:`basstler.code_rules.security_weakness`: the code ruff's security rules
report.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.code_rules.changed_lines import LinesChangedSince, StagedLines
from basstler.code_rules.checker import CheckerSuite
from basstler.code_rules.ruff_rules import RuffRule, RuffRuleChecker
from basstler.code_rules.rules.security import SecurityRules
from basstler.code_rules.security_weakness import SecurityRuleLeftOut
from basstler.git.commands import GitCommandRunner
from basstler.git.revision import UnresolvedRevision
from basstler.git_subcommand import GitSubcommand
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


@pytest.mark.parametrize(
    ("written", "rewritten", "is_reported"),
    [
        ("check=True,", "check=True,\n        shell=True,", True),
        ("close_fds=True,", "shell=True,", True),
        ("timeout=30,", "params={},", True),
        ('encoding="utf-8",', 'encoding="ascii",', True),
        ('"\\n",', '"",', False),
    ],
)
@pytest.mark.parametrize("is_staged", [True, False])
def test_a_change_touches_a_call_in_each_of_its_lines(
    written: str, rewritten: str, is_reported: bool, is_staged: bool, working_directory
):
    """
    Ruff reports the name of the function called alone, and the call that its result is
    used in is another one.
    """
    path = NewRepositoryFile(
        source=SecuritySnippet.CALLS_OVER_SEVERAL_LINES
    ).commit_into(directory=working_directory)
    git = GitCommandRunner(working_directory=working_directory)
    source = TextFile(path=path).read()
    assert source.count(written) == 1

    TextFile(path=path).write(text=source.replace(written, rewritten))
    git.run(GitSubcommand.ADD, path.name)

    suite = CheckerSuite(
        checkers=(SecurityRules.NO_KNOWN_WEAKNESSES.checker,),
        changed_lines=StagedLines(git=git)
        if is_staged
        else LinesChangedSince(git=git, revision=UnresolvedRevision.head),
    )
    assert bool(suite.violations(paths=[path])) is is_reported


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
