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
from basstler.code_rules.checker import (
    CheckedFile,
    CodeRuleChecker,
    CheckerSuite,
    CodeRuleViolation,
    StagedLines,
)
from basstler.code_rules.prose_length import ProseLengthChecker
from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DownstreamRequirementSnippet, ProseSnippet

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
    committed_lines = len(path.read_text(encoding="utf-8").splitlines())
    with path.open("a", encoding="utf-8") as source:
        source.write(
            f"\n{ProseSnippet.OVERLONG_ATTRIBUTE_DOCSTRING.read_text(encoding='utf-8')}"
        )
    GitCommandRunner(working_directory=repository).run("add", "module.py")
    checker_suite = CheckerSuite(
        checkers=(ProseLengthChecker(),),
        staged=StagedLines(git=GitCommandRunner(working_directory=repository)),
    )

    violations = checker_suite.violations(paths=[path])

    assert [violation.first_line > committed_lines for violation in violations] == [
        True
    ]


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        ("diff.noprefix", "true"),
        ("diff.mnemonicPrefix", "true"),
        ("diff.external", "true"),
    ],
)
def test_the_staged_change_is_read_however_git_shows_a_diff(
    tmp_path: Path, setting: str, value: str
):
    """
    A person's settings for the diffs they read do not hide a staged file from the
    check.
    """
    path = NewRepositoryFile(source=ProseSnippet.OVERLONG_MODULE_DOCSTRING).stage_into(
        directory=tmp_path
    )
    git = GitCommandRunner(working_directory=tmp_path)
    git.run("config", setting, value)

    assert StagedLines(git=git).files == [path.resolve()]


def test_the_lines_of_a_file_whose_name_is_not_ascii_are_its_own(repository):
    """
    They are neither missed nor counted as lines of the file listed before it.
    """
    path = repository / "überblick.py"
    TextFile(path=path).write(text="first = 1\nsecond = 2\n")
    git = GitCommandRunner(working_directory=repository)
    git.run("add", path.name)

    assert StagedLines(git=git).lines_by_file == {path.resolve(): {1, 2}}


@pytest.mark.parametrize(
    ("setting", "value"),
    [("diff.interHunkContext", "5"), ("diff.shortened.textconv", "head -n 1")],
)
def test_only_the_changed_lines_are_read_however_git_shows_a_diff(
    repository: Path, setting: str, value: str
):
    """
    Lines between two changes are not counted as changed, and lines are counted in the
    file itself, not in the text a person has git show for it.
    """
    TextFile(path=repository / ".gitattributes").write(text="*.py diff=shortened\n")
    path = repository / "counted.py"
    git = GitCommandRunner(working_directory=repository)
    TextFile(path=path).write(text="first = 1\nsecond = 2\nthird = 3\n")
    git.run("add", path.name)
    git.run("commit", "--quiet", "--message", "Add the counted module")
    TextFile(path=path).write(text="first = 10\nsecond = 2\nthird = 30\n")
    git.run("add", path.name)
    git.run("config", setting, value)

    assert StagedLines(git=git).lines_by_file == {path.resolve(): {1, 3}}


def test_code_a_staged_move_carries_over_unchanged_is_not_reported(repository):
    """
    Moving the module keeps its committed overlong docstring out of the check.
    """
    GitCommandRunner(working_directory=repository).run("mv", "module.py", "moved.py")
    checker_suite = CheckerSuite(
        checkers=(ProseLengthChecker(),),
        staged=StagedLines(git=GitCommandRunner(working_directory=repository)),
    )

    violations = checker_suite.violations(paths=[repository / "moved.py"])

    assert violations == []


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
