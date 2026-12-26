"""
Tests for :mod:`basstler.code_rules.abbreviated_name`: the names it reports.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from basstler.code_rules.abbreviated_name import AbbreviatedNameChecker
from basstler.code_rules.locations import CodeRulesProjectLocation
from basstler.locations import WorkspaceLocation

from basstler_testing.constants.paths import (
    AbbreviatedNameSnippet,
    RepositoryLocation,
)

from .marked_snippet import MarkedSnippet

# %% the projects and the snippets in them


def repository_listing(*, directory: Path, abbreviations: Path) -> Path:
    """
    :return: *directory*, made a repository whose list is a copy of *abbreviations*.
    """
    (directory / WorkspaceLocation.GIT_DIRECTORY).mkdir(parents=True)
    shutil.copy(abbreviations, directory / CodeRulesProjectLocation.ABBREVIATIONS)
    return directory


@pytest.fixture
def project(tmp_path) -> Path:
    """
    A repository listing what basstler's own does.
    """
    return repository_listing(
        directory=tmp_path / "project",
        abbreviations=(
            RepositoryLocation.ROOT / CodeRulesProjectLocation.ABBREVIATIONS
        ),
    )


def copied(*, snippet: AbbreviatedNameSnippet, to: Path) -> MarkedSnippet:
    """
    :return: *snippet* copied to *to*, where its path does not say it is a test's.
    """
    to.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(snippet, to)
    return MarkedSnippet(path=to)


def test_a_name_that_abbreviates_a_word_is_reported_where_it_is_chosen(project):
    """
    Once in its scope, whatever kind of name and case convention.
    """
    snippet = copied(
        snippet=AbbreviatedNameSnippet.REPORTED, to=project / "abbreviating.py"
    )
    assert snippet.reported_lines(checker=AbbreviatedNameChecker()) == (
        snippet.marked_lines
    )


def test_a_name_chosen_elsewhere_or_spelled_out_is_left_alone(project):
    """
    Each definition of the snippet says why its names stay.
    """
    snippet = copied(
        snippet=AbbreviatedNameSnippet.LEFT_ALONE, to=project / "kept_names.py"
    )
    assert snippet.reported_lines(checker=AbbreviatedNameChecker()) == (
        snippet.marked_lines
    )


def test_the_description_names_each_abbreviation_and_its_word(project):
    """
    In the order the name holds them.
    """
    snippet = copied(
        snippet=AbbreviatedNameSnippet.TWO_IN_ONE_NAME, to=project / "both.py"
    )
    [violation] = AbbreviatedNameChecker().violations(path=snippet.path)
    assert violation.description == (
        "`repo_dir` abbreviates `repository` as `repo`, `directory` as `dir`; "
        "spell it out"
    )


@pytest.mark.parametrize(
    "test_file",
    [
        "test_names.py",
        "names_test.py",
        "tests.py",
        "conftest.py",
        "tests/names.py",
        "test_support/names.py",
        "unit-test/names.py",
    ],
)
def test_the_tests_are_left_alone(project, test_file):
    """
    Whether a directory's name or the file's says they are tests.
    """
    snippet = copied(snippet=AbbreviatedNameSnippet.REPORTED, to=project / test_file)
    assert snippet.reported_code(checker=AbbreviatedNameChecker()) == []


@pytest.mark.parametrize("source_file", ["affected_tests.py", "names.py"])
def test_a_file_that_only_names_tests_is_not_one(project, source_file):
    """
    A file is a test's as pytest names them: ``test_`` first or ``_test`` last.
    """
    snippet = copied(
        snippet=AbbreviatedNameSnippet.TWO_IN_ONE_NAME, to=project / source_file
    )
    assert snippet.reported_lines(checker=AbbreviatedNameChecker()) == (
        snippet.marked_lines
    )


def test_a_link_to_a_file_outside_the_repository_is_checked(project, tmp_path):
    """
    The link's own place in the repository says whether it is a test's.
    """
    target = copied(
        snippet=AbbreviatedNameSnippet.TWO_IN_ONE_NAME, to=tmp_path / "linked.py"
    )
    link = project / "link.py"
    link.symlink_to(target.path)
    snippet = MarkedSnippet(path=link)
    assert snippet.reported_lines(checker=AbbreviatedNameChecker()) == (
        snippet.marked_lines
    )


# %% the project's own list


def test_the_names_reported_are_those_the_project_s_list_holds(tmp_path):
    """
    The list at the repository's root, read in lower case, and no other.
    """
    project = repository_listing(
        directory=tmp_path, abbreviations=AbbreviatedNameSnippet.PROJECT_LIST
    )
    snippet = copied(
        snippet=AbbreviatedNameSnippet.PROJECT_NAMES,
        to=project / "package" / "project_names.py",
    )
    assert snippet.reported_lines(checker=AbbreviatedNameChecker()) == (
        snippet.marked_lines
    )


@pytest.mark.parametrize("is_repository", [True, False])
def test_nothing_is_reported_where_no_list_asks_for_it(tmp_path, is_repository):
    """
    In a repository without a list, and outside any repository.
    """
    if is_repository:
        (tmp_path / WorkspaceLocation.GIT_DIRECTORY).mkdir()
    snippet = copied(
        snippet=AbbreviatedNameSnippet.REPORTED, to=tmp_path / "unlisted.py"
    )
    assert snippet.reported_code(checker=AbbreviatedNameChecker()) == []
