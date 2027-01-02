"""
Tests for :mod:`basstler.code_rules.shell_script`: what shellcheck finds in the shell
scripts a change touches.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

from basstler.class_property import classproperty
from basstler.code_rules.command_line import CodeRulesExitCode
from basstler.code_rules.environment import ShellcheckVariable
from basstler.code_rules.exceptions import ShellcheckFailed
from basstler.code_rules.shell_script import ShellScriptChecker, check_shell_scripts
from basstler.text_file import TextFile
from basstler_testing.constants.shell_scripts import ShellScriptSnippet

from .marked_snippet import MarkedSnippet
from .new_repository_file import NewRepositoryFile


def rendered_violations(*, path: Path) -> list[str]:
    """
    :return: Everything the check finds in a script, as the command prints it.
    """
    return [
        violation.render() for violation in ShellScriptChecker().violations(path=path)
    ]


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


def test_a_change_that_keeps_a_script_from_parsing_is_reported_wherever_it_is(
    tmp_path, monkeypatch, capsys
):
    """
    A function's end replaced by other code is reported, though shellcheck names lines
    the change leaves alone.
    """
    path = NewRepositoryFile(
        source=ShellScriptSnippet.BLOCKS, name="script.sh"
    ).commit_into(directory=tmp_path)
    monkeypatch.chdir(tmp_path)
    parsed = TextFile(path=path).read()
    assert list(ShellScriptChecker().violations(path=path)) == []

    TextFile(path=path).write(text=parsed.replace("\n}\n", '\ncd "$1"\n'))

    assert check_shell_scripts() == CodeRulesExitCode.CHANGES_NEEDED
    assert capsys.readouterr().err.splitlines() == rendered_violations(path=path)


def test_a_deletion_that_keeps_a_script_from_parsing_is_reported(
    tmp_path, monkeypatch, capsys
):
    """
    A condition's end taken away is reported, though the change adds no line.
    """
    path = NewRepositoryFile(
        source=ShellScriptSnippet.BLOCKS, name="script.sh"
    ).commit_into(directory=tmp_path)
    monkeypatch.chdir(tmp_path)
    parsed = TextFile(path=path).read()
    assert list(ShellScriptChecker().violations(path=path)) == []

    TextFile(path=path).write(text=parsed.removesuffix("fi\n"))

    assert check_shell_scripts() == CodeRulesExitCode.CHANGES_NEEDED
    assert capsys.readouterr().err.splitlines() == rendered_violations(path=path)


def test_an_edit_of_a_script_that_did_not_parse_is_reported(
    tmp_path, monkeypatch, capsys
):
    """
    A script that did not parse fails the check once a change touches it, not before.
    """
    unparsed = tmp_path / "unparsed.sh"
    parsed = TextFile(path=ShellScriptSnippet.BLOCKS).read()
    TextFile(path=unparsed).write(text=parsed.removesuffix("fi\n"))
    repository = tmp_path / "repository"
    repository.mkdir()
    path = NewRepositoryFile(source=unparsed, name="script.sh").commit_into(
        directory=repository
    )
    monkeypatch.chdir(repository)
    assert rendered_violations(path=path) != []
    assert check_shell_scripts() == CodeRulesExitCode.SUCCESS

    TextFile(path=path).write(text=f"{TextFile(path=path).read()}greet again\n")

    assert check_shell_scripts() == CodeRulesExitCode.CHANGES_NEEDED
    assert capsys.readouterr().err.splitlines() == rendered_violations(path=path)


def test_options_in_the_environment_change_nothing(monkeypatch):
    """
    The variable shellcheck reads options from leaves no finding out.
    """
    snippet = MarkedSnippet(path=ShellScriptSnippet.FINDINGS)
    assert snippet.reported_lines(checker=ShellScriptChecker()) == snippet.marked_lines

    monkeypatch.setenv(ShellcheckVariable.OPTIONS, "--exclude=SC2164,SC2154")

    assert snippet.reported_lines(checker=ShellScriptChecker()) == snippet.marked_lines


def test_a_configuration_file_changes_nothing(tmp_path):
    """
    The configuration beside a script leaves no finding out.
    """
    path = Path(shutil.copy(ShellScriptSnippet.FINDINGS, tmp_path))
    snippet = MarkedSnippet(path=path)
    assert snippet.reported_lines(checker=ShellScriptChecker()) == snippet.marked_lines

    TextFile(path=tmp_path / ".shellcheckrc").write(text="disable=SC2164,SC2154\n")

    assert snippet.reported_lines(checker=ShellScriptChecker()) == snippet.marked_lines


def test_a_script_named_like_an_option_is_read(tmp_path, monkeypatch):
    """
    A file name with a leading dash is a path.
    """
    shutil.copy(ShellScriptSnippet.FINDINGS, tmp_path / "--version.sh")
    monkeypatch.chdir(tmp_path)
    snippet = MarkedSnippet(path=Path("--version.sh"))

    assert snippet.marked_lines != []
    assert snippet.reported_lines(checker=ShellScriptChecker()) == snippet.marked_lines


@pytest.mark.skipif(
    sys.platform != "linux", reason="Only Linux keeps any byte in a file name"
)
def test_a_script_whose_name_is_not_utf_8_is_read(tmp_path):
    """
    What shellcheck prints repeats the name.
    """
    path = tmp_path / "script\udcff.sh"
    shutil.copy(ShellScriptSnippet.FINDINGS, path)
    snippet = MarkedSnippet(path=path)

    assert snippet.marked_lines != []
    assert snippet.reported_lines(checker=ShellScriptChecker()) == snippet.marked_lines


def test_a_missing_shellcheck_is_an_error(tmp_path):
    """
    A machine without shellcheck finds no script to be without findings.
    """

    class MissingProgramChecker(ShellScriptChecker):
        """
        A check whose shellcheck is not installed.
        """

        @classproperty
        def program(cls) -> Path:
            """
            A file that is not there.
            """
            return tmp_path / "shellcheck"

    with pytest.raises(ShellcheckFailed):
        list(MissingProgramChecker().violations(path=ShellScriptSnippet.FINDINGS))


def test_a_script_shellcheck_cannot_read_is_an_error(tmp_path):
    """
    A file that is not there is not one without findings.
    """
    with pytest.raises(ShellcheckFailed):
        list(ShellScriptChecker().violations(path=tmp_path / "missing.sh"))
