"""
Tests for :mod:`basstler.code_rules.checker`: running checkers over the files of the
kind each reads and the code a staged change touches.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import override

import pytest

from basstler.class_property import classproperty
from basstler.code_rules import rules
from basstler.code_rules.checker import (
    CheckedFile,
    CodeRuleChecker,
    CheckerSuite,
    CodeRuleViolation,
    LinesSinceCommit,
    StagedLines,
)
from basstler.code_rules.prose_length import ProseLengthChecker
from basstler.code_rules.rule_module import RuleModule
from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile

from basstler_testing.constants.paths import (
    DownstreamRequirementSnippet,
    ProseSnippet,
    RuleSectionsFile,
)

from .new_repository_file import NewRepositoryFile

# %% the staged change


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    """
    :return: A git repository whose one commit holds an overlong module docstring.
    """
    NewRepositoryFile(source=ProseSnippet.OVERLONG_MODULE_DOCSTRING).commit_into(
        directory=tmp_path
    )
    return tmp_path


def test_only_code_the_staged_change_touches_is_reported(repository):
    """
    The committed overlong module docstring is left alone; the overlong attribute
    docstring the staged change appends is reported.
    """
    path = repository / "module.py"
    committed_lines = len(TextFile(path=path).read().splitlines())
    with path.open("a", encoding="utf-8") as source:
        source.write(
            f"\n{TextFile(path=ProseSnippet.OVERLONG_ATTRIBUTE_DOCSTRING).read()}"
        )
    GitCommandRunner(working_directory=repository).run("add", "module.py")
    checker_suite = CheckerSuite(
        checkers=(ProseLengthChecker(),),
        changed_lines=StagedLines(git=GitCommandRunner(working_directory=repository)),
    )

    violations = checker_suite.violations(paths=[path])

    assert [violation.first_line > committed_lines for violation in violations] == [
        True
    ]


def test_code_a_staged_move_carries_over_unchanged_is_not_reported(repository):
    """
    Moving the module keeps its committed overlong docstring out of the check.
    """
    GitCommandRunner(working_directory=repository).run("mv", "module.py", "moved.py")
    checker_suite = CheckerSuite(
        checkers=(ProseLengthChecker(),),
        changed_lines=StagedLines(git=GitCommandRunner(working_directory=repository)),
    )

    violations = checker_suite.violations(paths=[repository / "moved.py"])

    assert violations == []


# %% the change since a commit


def test_only_lines_of_the_branch_are_changed_since_a_commit_it_left(repository):
    """
    A line the branch commits is changed since the commit it started from and since a
    later one beside it, whose own lines the branch lacks.
    """
    path = repository / "module.py"
    git = GitCommandRunner(working_directory=repository)
    start = git.run("rev-parse", "HEAD").strip()
    committed = TextFile(path=path).read()
    line_count = len(committed.splitlines())
    TextFile(path=path).write(text=f"{committed}beside = 1\nbeside_too = 2\n")
    git.run("commit", "--quiet", "--all", "-m", "Beside the branch")
    beside = git.run("rev-parse", "HEAD").strip()
    git.run("checkout", "--quiet", "--detach", start)
    TextFile(path=path).write(text=f"{committed}on_the_branch = 1\n")
    git.run("commit", "--quiet", "--all", "-m", "On the branch")

    assert [
        LinesSinceCommit(git=git, commit=commit).find_changed_lines(path=path)
        for commit in (start, beside)
    ] == [{line_count + 1}] * 2


# %% the kind of file each checker reads


@dataclass(frozen=True, kw_only=True)
class EveryFileReportingChecker(CodeRuleChecker):
    """
    Reports the first line of every file it is given.
    """

    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        yield CodeRuleViolation(
            path=path, first_line=1, last_line=1, description="given"
        )


@dataclass(frozen=True, kw_only=True)
class EveryMetadataReportingChecker(EveryFileReportingChecker):
    """
    Reads distribution metadata, reporting the first line of every file it is given.
    """

    @classproperty
    @override
    def checked_file(cls) -> CheckedFile:
        return CheckedFile.DISTRIBUTION_METADATA


def test_each_file_is_given_only_to_the_checkers_reading_its_kind():
    """
    A Python file goes to the checker reading Python sources, a ``pyproject.toml`` to
    the one reading distribution metadata.
    """
    python_checker = EveryFileReportingChecker()
    metadata_checker = EveryMetadataReportingChecker()
    python_source = ProseSnippet.OVERLONG_MODULE_DOCSTRING.value
    metadata = DownstreamRequirementSnippet.SIBLING_PINS.value

    given = {
        checker: [
            violation.path
            for violation in CheckerSuite(checkers=(checker,)).violations(
                paths=[python_source, metadata]
            )
        ]
        for checker in (python_checker, metadata_checker)
    }

    assert given == {python_checker: [python_source], metadata_checker: [metadata]}


# %% the files a checker need not parse


@pytest.mark.parametrize(
    "checker",
    [
        checker
        for checker in RuleModule(module=rules).checkers
        if checker.required_texts
    ],
    ids=lambda checker: type(checker).__name__,
)
def test_a_file_without_a_text_every_violation_holds_is_not_parsed(checker):
    """
    A document, which would not parse as Python, breaks no rule about a word it lacks.
    """
    assert list(checker.violations(path=RuleSectionsFile.EXPECTED_TEXT.value)) == []
