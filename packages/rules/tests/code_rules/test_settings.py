"""
Tests for :mod:`basstler.code_rules.settings`: the files a project excludes from the
check and the rules it disables.
"""

from __future__ import annotations

import codecs
import shutil
import tomllib
from pathlib import Path

import pytest
from pydantic import ValidationError

from basstler.code_rules.command_line import CodeRulesExitCode, check, fix
from basstler.code_rules.exceptions import UnknownDisabledRules
from basstler.code_rules.instructions import AgentsInstructions
from basstler.code_rules.locale_encoding import LocaleEncodingChecker
from basstler.code_rules.rules.code_quality import DocumentationRules
from basstler.code_rules.rules.size_limits import SizeLimitsRules
from basstler.code_rules.ruleset import ProjectCodeRules
from basstler.code_rules.settings import CodeRulesSettings, ProjectMetadata
from basstler.git.commands import GitCommandRunner
from basstler.git_option import GitOption
from basstler.git_subcommand import GitSubcommand
from basstler.locations import ProjectLocation, WorkspaceLocation
from basstler.text_file import TextFile
from basstler_testing.constants.paths import (
    CodeRulesSettingsSnippet,
    DocstringSnippet,
    PlaybookSnippet,
    ProseSnippet,
    RuleFixExample,
    RuleFixExampleFile,
)
from basstler_testing.constants.size_limits import LengthLimitSettings

# %% a project with settings


@pytest.fixture
def project_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    :return: An empty repository, made the working directory.
    """
    GitCommandRunner(working_directory=tmp_path).run(
        GitSubcommand.INITIALIZE, GitOption.QUIET
    )
    monkeypatch.chdir(tmp_path)
    return tmp_path


def copy_into(project_root: Path, source: Path, relative_path: Path) -> Path:
    """
    :return: The copy of *source* at *relative_path* in the project.
    """
    destination = project_root / relative_path
    destination.parent.mkdir(exist_ok=True)
    return Path(shutil.copyfile(source, destination))


# %% files a project excludes


@pytest.mark.parametrize(
    ("relative_path", "exit_code"),
    [
        ("excluded/module.py", CodeRulesExitCode.SUCCESS),
        ("module.py", CodeRulesExitCode.CHANGES_NEEDED),
        ("kept/excluded/module.py", CodeRulesExitCode.CHANGES_NEEDED),
    ],
)
def test_only_the_files_a_project_excludes_are_left_unchecked(
    relative_path: str, exit_code: CodeRulesExitCode, project_root: Path
):
    """
    The pattern is searched for in the path from the project's root.
    """
    copy_into(
        project_root, CodeRulesSettingsSnippet.EXCLUDING, WorkspaceLocation.METADATA
    )
    (project_root / "kept").mkdir()
    path = copy_into(project_root, ProseSnippet.COMMENT_BLOCKS, Path(relative_path))

    assert check([path], all_lines=True) == exit_code


def test_settings_after_a_byte_order_mark_are_read(project_root: Path):
    """
    Some editors write the mark before the text of a ``pyproject.toml``.
    """
    (project_root / WorkspaceLocation.METADATA).write_bytes(
        codecs.BOM_UTF8 + CodeRulesSettingsSnippet.EXCLUDING.read_bytes()
    )
    path = copy_into(
        project_root, ProseSnippet.COMMENT_BLOCKS, Path("excluded/module.py")
    )

    assert check([path], all_lines=True) == CodeRulesExitCode.SUCCESS


def test_a_file_a_project_excludes_is_not_fixed(project_root: Path):
    """
    The fix leaves alone what the check does.
    """
    copy_into(
        project_root, CodeRulesSettingsSnippet.EXCLUDING, WorkspaceLocation.METADATA
    )
    source = (
        RuleFixExample.DIRECTORY
        / LocaleEncodingChecker.__name__
        / "subprocess-text-switch"
        / RuleFixExampleFile.BEFORE
    )
    path = copy_into(project_root, source, Path("excluded") / source.name)

    assert fix([path]) == CodeRulesExitCode.SUCCESS
    assert path.read_bytes() == source.read_bytes()


def test_a_playbook_among_the_files_a_repository_excludes_is_not_read(
    project_root: Path,
):
    """
    A directory with a playbook is a project of its own, yet the repository around it
    excludes its files too; reading this playbook would raise.
    """
    copy_into(
        project_root, CodeRulesSettingsSnippet.EXCLUDING, WorkspaceLocation.METADATA
    )
    playbook = copy_into(
        project_root,
        PlaybookSnippet.UNDECLARED / ProjectLocation.PLAYBOOK,
        Path("excluded") / ProjectLocation.PLAYBOOK,
    )
    GitCommandRunner(working_directory=project_root).run(
        GitSubcommand.ADD, playbook.relative_to(project_root).as_posix()
    )

    assert check([playbook], all_lines=True) == CodeRulesExitCode.SUCCESS


# %% rules a project disables


def test_a_disabled_rule_is_not_checked(project_root: Path):
    """
    An overlong docstring passes once the project disables the rule against it.
    """
    path = copy_into(
        project_root, ProseSnippet.OVERLONG_MODULE_DOCSTRING, Path("module.py")
    )
    assert check([path], all_lines=True) == CodeRulesExitCode.CHANGES_NEEDED

    copy_into(
        project_root,
        CodeRulesSettingsSnippet.DISABLING_SHORT_DOCSTRINGS,
        WorkspaceLocation.METADATA,
    )

    assert check([path], all_lines=True) == CodeRulesExitCode.SUCCESS


def test_the_other_rules_are_checked_when_one_is_disabled(project_root: Path):
    """
    Missing docstrings are reported although the rule on long ones is disabled.
    """
    copy_into(
        project_root,
        CodeRulesSettingsSnippet.DISABLING_SHORT_DOCSTRINGS,
        WorkspaceLocation.METADATA,
    )
    path = copy_into(
        project_root, DocstringSnippet.NO_MODULE_DOCSTRING, Path("module.py")
    )

    assert check([path], all_lines=True) == CodeRulesExitCode.CHANGES_NEEDED


def test_the_instructions_leave_a_disabled_rule_out(project_root: Path):
    """
    ``AGENTS.md`` lists only the rules the project follows.
    """
    statement = DocumentationRules.SHORT_DOCSTRINGS.statement
    assert (
        statement
        in AgentsInstructions.from_repository(repository_root=project_root).text
    )

    copy_into(
        project_root,
        CodeRulesSettingsSnippet.DISABLING_SHORT_DOCSTRINGS,
        WorkspaceLocation.METADATA,
    )

    assert (
        statement
        not in AgentsInstructions.from_repository(repository_root=project_root).text
    )


def test_a_section_whose_every_rule_is_disabled_has_no_heading():
    """
    Its subsections and those of other sections stay.
    """
    disabled = tuple(DocumentationRules)

    assert not DocumentationRules.has_enabled_rules(disabled_rules=disabled)
    assert DocumentationRules not in DocumentationRules.parent.enabled_subsections(
        disabled_rules=disabled
    )


@pytest.mark.parametrize(
    ("settings", "unknown_name"),
    [
        (
            CodeRulesSettingsSnippet.DISABLING_AN_UNKNOWN_RULE,
            "DocumentationRules.NO_SUCH_RULE",
        ),
        (
            CodeRulesSettingsSnippet.DISABLING_AN_UNCHECKED_RULE,
            "NamingRules.NEVER_ABBREVIATE",
        ),
    ],
)
def test_disabling_a_rule_nothing_checks_is_an_error(
    settings: CodeRulesSettingsSnippet, unknown_name: str, project_root: Path
):
    """
    A misspelled name would otherwise leave the rule in force without a word.
    """
    copy_into(project_root, settings, WorkspaceLocation.METADATA)

    with pytest.raises(UnknownDisabledRules) as error:
        ProjectCodeRules.from_project(project_root=project_root)

    assert error.value.unknown_names == (unknown_name,)


def test_a_setting_that_is_no_list_is_an_error(project_root: Path):
    """
    A single text is refused rather than read as a list of its letters.
    """
    copy_into(
        project_root,
        CodeRulesSettingsSnippet.TEXT_INSTEAD_OF_LIST,
        WorkspaceLocation.METADATA,
    )

    with pytest.raises(ValidationError):
        ProjectCodeRules.from_project(project_root=project_root)


# %% limits a project sets


@pytest.fixture
def limits() -> CodeRulesSettings:
    """
    :return: What :attr:`LengthLimitSettings.LIMITING_LENGTHS` states.
    """
    return ProjectMetadata.from_json(
        data=tomllib.loads(TextFile(path=LengthLimitSettings.LIMITING_LENGTHS).read())
    ).tool.basstler.code_rules


def test_a_function_is_held_to_the_limit_its_project_sets(
    project_root: Path, limits: CodeRulesSettings
):
    """
    A body one line longer passes until the project sets the limit.
    """
    path = project_root / "module.py"
    body = "    size = 1\n" * (limits.function_length_limit + 1)
    TextFile(path=path).write(text=f"def set_size():\n{body}")
    assert find_overlong_code(path=path, rule=SizeLimitsRules.SHORT_FUNCTIONS) == []

    copy_into(
        project_root,
        LengthLimitSettings.LIMITING_LENGTHS,
        WorkspaceLocation.METADATA,
    )

    assert find_overlong_code(path=path, rule=SizeLimitsRules.SHORT_FUNCTIONS) == [1]


def test_a_module_is_held_to_the_limit_its_project_sets(
    project_root: Path, limits: CodeRulesSettings
):
    """
    A module one line longer passes until the project sets the limit.
    """
    path = project_root / "module.py"
    TextFile(path=path).write(text="size = 1\n" * (limits.module_length_limit + 1))
    assert find_overlong_code(path=path, rule=SizeLimitsRules.SHORT_MODULES) == []

    copy_into(
        project_root,
        LengthLimitSettings.LIMITING_LENGTHS,
        WorkspaceLocation.METADATA,
    )

    assert find_overlong_code(path=path, rule=SizeLimitsRules.SHORT_MODULES) == [1]


def find_overlong_code(*, path: Path, rule: SizeLimitsRules) -> list[int]:
    """
    :param path: A module in a project's root.
    :param rule: A limit on length.
    :return: The first line of each place in it over the limit the project follows.
    """
    code_rules = ProjectCodeRules.from_project(project_root=path.parent)
    checker = code_rules.checkers[code_rules.checked_rules.index(rule)]
    return [violation.first_line for violation in checker.violations(path=path)]


@pytest.mark.parametrize(
    "rule", [SizeLimitsRules.SHORT_FUNCTIONS, SizeLimitsRules.SHORT_MODULES]
)
def test_the_instructions_name_the_limit_a_project_sets(
    rule: SizeLimitsRules, project_root: Path, limits: CodeRulesSettings
):
    """
    ``AGENTS.md`` states the limit the check holds the project to.
    """
    limited = rule.configured_by(settings=limits).statement
    before = AgentsInstructions.from_repository(repository_root=project_root).text
    assert rule.statement in before
    assert limited not in before

    copy_into(
        project_root,
        LengthLimitSettings.LIMITING_LENGTHS,
        WorkspaceLocation.METADATA,
    )

    after = AgentsInstructions.from_repository(repository_root=project_root).text
    assert rule.statement not in after
    assert limited in after


@pytest.mark.parametrize(
    "settings",
    [
        LengthLimitSettings.NO_FUNCTION_LINES_ALLOWED,
        LengthLimitSettings.NO_MODULE_LINES_ALLOWED,
        LengthLimitSettings.LIMIT_AS_TEXT,
        LengthLimitSettings.LIMIT_AS_TRUTH_VALUE,
    ],
)
def test_a_limit_that_is_no_positive_number_is_an_error(
    settings: LengthLimitSettings, project_root: Path
):
    """
    It is refused rather than read as some number of lines.
    """
    copy_into(project_root, settings, WorkspaceLocation.METADATA)

    with pytest.raises(ValidationError):
        ProjectCodeRules.from_project(project_root=project_root)
