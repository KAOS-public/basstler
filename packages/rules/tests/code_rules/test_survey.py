"""
Tests for :mod:`basstler.code_rules.survey`: counting what the source checkers find in a
whole repository.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.command_line import CodeRulesExitCode, survey
from basstler.code_rules.exceptions import UnknownSourceRuleError
from basstler.code_rules.module_source import ModuleSource
from basstler.code_rules.ruleset import ProjectCodeRules
from basstler.code_rules.source_checker import SourceChecker
from basstler.code_rules.survey import RepositorySurvey, SurveyResult
from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DocstringSnippet

from .new_repository_file import NewRepositoryFile

# %% the surveyed repository


@dataclass(frozen=True)
class EveryClassChecker(SourceChecker):
    """
    Reports every class.
    """

    def violations_of_module(self, module: ModuleSource) -> Iterator[CodeRuleViolation]:
        for definition in module.classes:
            yield CodeRuleViolation(
                module.path,
                definition.node.lineno,
                definition.node.end_lineno,
                definition.node.name,
            )


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    """
    :return: A repository whose one commit holds a module defining classes and
        functions, beside a file git does not track.
    """
    NewRepositoryFile(DocstringSnippet.UNDOCUMENTED_DEFINITIONS).commit_into(tmp_path)
    TextFile(tmp_path / "untracked.py").write("class Untracked: ...\n")
    return tmp_path


@pytest.fixture
def result(repository) -> SurveyResult:
    """
    :return: What :class:`EveryClassChecker` finds in the repository.
    """
    return RepositorySurvey(repository, (EveryClassChecker(),)).run()


# %% counting


def test_every_line_of_every_tracked_file_is_checked(repository, result):
    """
    The untracked file beside it is not read.
    """
    module = ModuleSource(repository / "module.py")
    assert [(finding.path, finding.description) for finding in result.findings] == [
        ("module.py", definition.node.name) for definition in module.classes
    ]


def test_the_lines_and_functions_read_are_counted(repository, result):
    """
    Methods count as functions.
    """
    module = ModuleSource(repository / "module.py")
    assert result.line_count == len(module.text.splitlines())
    assert result.function_count == len(module.functions)


def test_a_file_that_is_not_valid_python_is_named_and_the_rest_checked(
    repository, result
):
    """
    One broken file costs only its own findings.
    """
    TextFile(repository / "broken.py").write("def broken(:\n")
    GitCommandRunner(repository).run("add", "broken.py")

    with_broken_file = RepositorySurvey(repository, (EveryClassChecker(),)).run()

    assert with_broken_file.unparsed_paths == (Path("broken.py"),)
    assert with_broken_file.findings == result.findings


# %% choosing the rules


def test_a_rule_is_named_after_its_checker():
    """
    The class name without its suffix, hyphenated.
    """
    assert EveryClassChecker.rule_name == "every-class"


def test_a_rule_no_source_checker_has_is_refused(repository):
    """
    A misspelled rule never counts as one without findings.
    """
    with pytest.raises(UnknownSourceRuleError):
        ProjectCodeRules.of_project(repository).source_checkers(["no-such-rule"])


# %% the command


def test_the_command_writes_one_finding_a_line(repository, tmp_path):
    """
    Each line is a finding of the same survey run directly.
    """
    findings = tmp_path / "findings.jsonl"

    assert survey(repository, findings=findings) == CodeRulesExitCode.SUCCESS

    expected = RepositorySurvey(
        repository, ProjectCodeRules.of_project(Path.cwd()).source_checkers()
    ).run()
    assert [
        json.loads(line)["description"]
        for line in TextFile(findings).read().splitlines()
    ] == [finding.description for finding in expected.findings]
