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
from basstler.git.commands import GitCommandRunner
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand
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
    playbook = shutil.copy(
        PlaybookFile(project_root=PlaybookSnippet.DECLARED).path, tmp_path
    )
    GitCommandRunner(working_directory=tmp_path).run(GitSubcommand.ADD, playbook)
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


# %% playbooks the repository does not hold


@pytest.fixture
def playbook_around_the_repository(tmp_path, monkeypatch) -> Path:
    """
    :return: The folder of a playbook, in a repository around the current directory's.
    """
    working_repository = tmp_path / "working-repository"
    working_repository.mkdir()
    GitCommandRunner(working_directory=working_repository).run(
        GitSubcommand.INITIALIZE, GitOption.QUIET
    )
    monkeypatch.chdir(working_repository)
    return tmp_path


@pytest.fixture
def playbook_of_an_unpacked_archive(tmp_path, monkeypatch) -> Path:
    """
    :return: The folder of a playbook, in the current directory's repository, which does
        not track it.
    """
    monkeypatch.chdir(tmp_path)
    archive = tmp_path / "archive"
    archive.mkdir()
    return archive


@pytest.fixture(
    params=["playbook_around_the_repository", "playbook_of_an_unpacked_archive"]
)
def module_of_an_untracked_playbook(rule_breaking_module, request) -> Path:
    """
    :return: A module with a fixable violation, beside a playbook that cannot be run and
        that the repository of the current directory does not track.
    """
    folder = request.getfixturevalue(request.param)
    shutil.copy(PlaybookFile(project_root=PlaybookSnippet.UNDECLARED).path, folder)
    return Path(shutil.copy(rule_breaking_module, folder))


@pytest.mark.parametrize(
    "run",
    [lambda path: check([path], all_lines=True), lambda path: fix([path])],
    ids=[CodeRulesCommand.CHECK, CodeRulesCommand.FIX],
)
def test_a_playbook_the_repository_does_not_track_is_not_run(
    run, module_of_an_untracked_playbook, capsys
):
    """
    Its files are held to every installed rule, and the user is told that the choice
    beside them was left unread.
    """
    assert run(module_of_an_untracked_playbook) == CodeRulesExitCode.CHANGES_NEEDED

    (project,) = ProjectFiles.group_by_project(paths=[module_of_an_untracked_playbook])
    assert project.leaves_playbook_unread
    assert project.unchosen_rules_notice(found_violations=True) in (
        capsys.readouterr().err.splitlines()
    )


def test_a_clean_file_still_names_the_unread_playbook(
    module_of_an_untracked_playbook, capsys
):
    """
    Finding nothing does not tell that the rules chosen there hold.
    """
    fix([module_of_an_untracked_playbook])
    capsys.readouterr()

    assert fix([module_of_an_untracked_playbook]) == CodeRulesExitCode.SUCCESS
    (project,) = ProjectFiles.group_by_project(paths=[module_of_an_untracked_playbook])
    assert project.unchosen_rules_notice(found_violations=False) in (
        capsys.readouterr().err.splitlines()
    )


def test_the_playbook_of_the_current_directory_is_run_before_git_tracks_it(
    rule_breaking_module,
):
    """
    Running the command where a playbook lies chooses it, as for one just written.
    """
    folder = rule_breaking_module.parent
    shutil.copy(PlaybookFile(project_root=PlaybookSnippet.DECLARED).path, folder)

    assert check([rule_breaking_module], all_lines=True) == CodeRulesExitCode.SUCCESS
