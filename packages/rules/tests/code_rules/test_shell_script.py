"""
Tests for :mod:`basstler.code_rules.shell_script`: what shellcheck finds in the shell
scripts a change touches.
"""

from __future__ import annotations

import pytest

from basstler.code_rules.command_line import CodeRulesExitCode
from basstler.code_rules.exceptions import ShellcheckFailed
from basstler.code_rules.shell_script import ShellScriptChecker, check_shell_scripts
from basstler.text_file import TextFile
from basstler_testing.constants.shell_scripts import ShellScriptSnippet

from .marked_snippet import MarkedSnippet
from .new_repository_file import NewRepositoryFile


def test_warnings_are_reported_but_for_those_left_out():
    """
    A variable a sourced script reads, a script that is sourced and a mere remark of
    shellcheck are not reported.
    """
    snippet = MarkedSnippet(path=ShellScriptSnippet.FINDINGS)

    assert snippet.marked_lines != []
    assert snippet.reported_lines(checker=ShellScriptChecker()) == snippet.marked_lines


def test_only_the_lines_changed_since_the_revision_are_checked(
    tmp_path, monkeypatch, capsys
):
    """
    What was there before the change does not fail the check, and what it adds does.
    """
    path = NewRepositoryFile(
        source=ShellScriptSnippet.FINDINGS, name="script.sh"
    ).commit_into(directory=tmp_path)
    monkeypatch.chdir(tmp_path)
    assert check_shell_scripts() == CodeRulesExitCode.SUCCESS
    committed = TextFile(path=path).read()

    TextFile(path=path).write(text=f'{committed}cd "$2"\n')

    assert check_shell_scripts() == CodeRulesExitCode.CHANGES_NEEDED
    *_, added = ShellScriptChecker().violations(path=path)
    assert added.first_line == len(committed.splitlines()) + 1
    assert capsys.readouterr().err.splitlines() == [added.render()]


def test_a_script_shellcheck_cannot_read_is_an_error(tmp_path):
    """
    A file that is not there is not one without findings.
    """
    with pytest.raises(ShellcheckFailed):
        list(ShellScriptChecker().violations(path=tmp_path / "missing.sh"))
