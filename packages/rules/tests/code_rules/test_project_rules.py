"""
Tests that ``basstler code-rules`` holds each file to the rules its own project chose.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from basstler.code_rules.command_line import CodeRulesExitCode, check, fix
from basstler.code_rules.commands import CodeRulesCommand
from basstler.code_rules.locale_encoding import LocaleEncodingChecker
from basstler.code_rules.ruleset import ProjectFiles
from basstler.locations import WorkspaceLocation
from basstler.playbook.playbook import PlaybookFile
from basstler.text_file import TextFile

from basstler_testing.constants.paths import (
    PlaybookSnippet,
    RuleFixExample,
    RuleFixExampleFile,
)

from .new_repository_file import NewRepositoryFile


@pytest.fixture
def rule_breaking_module(tmp_path, monkeypatch) -> Path:
    """
    :return: A module with a fixable violation, in a folder of a repository that is the
        working directory.
    """
    path = NewRepositoryFile(
        source=RuleFixExample.DIRECTORY
        / LocaleEncodingChecker.__name__
        / "subprocess-text-switch"
        / RuleFixExampleFile.BEFORE
    ).stage_into(directory=tmp_path)
    folder = tmp_path / "package"
    folder.mkdir()
    monkeypatch.chdir(folder)
    return path.rename(folder / path.name)


def test_a_folder_of_a_project_is_held_to_the_rules_the_project_chose(
    rule_breaking_module, tmp_path
):
    """
    Run in a folder below the playbook that chooses no code rules, the check reports
    nothing and the fix changes nothing.
    """
    shutil.copy(PlaybookFile(project_root=PlaybookSnippet.DECLARED).path, tmp_path)
    source = TextFile(path=rule_breaking_module)
    before = source.read()

    assert check([source.path], all_lines=True) == CodeRulesExitCode.SUCCESS
    assert fix([source.path]) == CodeRulesExitCode.SUCCESS
    assert source.read() == before


@pytest.mark.parametrize(
    "run",
    [lambda path: check([path], all_lines=True), lambda path: fix([path])],
    ids=[CodeRulesCommand.CHECK, CodeRulesCommand.FIX],
)
def test_a_project_that_chose_no_rules_is_told_which_were_used(
    run, rule_breaking_module, capsys
):
    """
    What was reported or fixed in a project without a playbook comes with the rules it
    was held to.
    """
    assert run(rule_breaking_module) == CodeRulesExitCode.CHANGES_NEEDED

    (project,) = ProjectFiles.group_by_project(paths=[rule_breaking_module])
    assert project.unchosen_rules_notice(found_violations=True) in (
        capsys.readouterr().err.splitlines()
    )


# %% files of another repository


@pytest.fixture
def module_of_another_repository(rule_breaking_module, tmp_path, monkeypatch) -> Path:
    """
    :return: A module with a fixable violation, in a repository around the working
        directory's whose playbook cannot be run.
    """
    working_repository = tmp_path / "working-repository"
    (working_repository / WorkspaceLocation.GIT_DIRECTORY).mkdir(parents=True)
    monkeypatch.chdir(working_repository)
    shutil.copy(PlaybookFile(project_root=PlaybookSnippet.UNDECLARED).path, tmp_path)
    return rule_breaking_module


@pytest.mark.parametrize(
    "run",
    [lambda path: check([path], all_lines=True), lambda path: fix([path])],
    ids=[CodeRulesCommand.CHECK, CodeRulesCommand.FIX],
)
def test_the_playbook_of_another_repository_is_not_run(
    run, module_of_another_repository, capsys
):
    """
    Its files are held to every installed rule, and the user is told that its own choice
    was left unread.
    """
    assert run(module_of_another_repository) == CodeRulesExitCode.CHANGES_NEEDED

    (project,) = ProjectFiles.group_by_project(paths=[module_of_another_repository])
    assert project.leaves_playbook_unread
    assert project.unchosen_rules_notice(found_violations=True) in (
        capsys.readouterr().err.splitlines()
    )


def test_a_clean_file_of_another_repository_still_names_the_unread_playbook(
    module_of_another_repository, capsys
):
    """
    Finding nothing does not tell that the rules chosen there hold.
    """
    fix([module_of_another_repository])
    capsys.readouterr()

    assert fix([module_of_another_repository]) == CodeRulesExitCode.SUCCESS
    (project,) = ProjectFiles.group_by_project(paths=[module_of_another_repository])
    assert project.unchosen_rules_notice(found_violations=False) in (
        capsys.readouterr().err.splitlines()
    )
