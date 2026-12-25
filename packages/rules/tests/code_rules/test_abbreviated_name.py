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

from basstler_testing.constants.paths import AbbreviatedNameSnippet

from .marked_snippet import MarkedSnippet

# %% the snippets, outside any test directory


def copied(*, snippet: AbbreviatedNameSnippet, to: Path) -> MarkedSnippet:
    """
    :return: *snippet* copied to *to*, where its path does not say it is a test's.
    """
    to.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(snippet, to)
    return MarkedSnippet(path=to)


def test_a_name_that_abbreviates_a_word_is_reported_where_it_is_chosen(tmp_path):
    """
    Once in its scope, whatever kind of name and case convention.
    """
    snippet = copied(
        snippet=AbbreviatedNameSnippet.REPORTED, to=tmp_path / "abbreviating.py"
    )
    assert snippet.reported_lines(checker=AbbreviatedNameChecker()) == (
        snippet.marked_lines
    )


def test_a_name_chosen_elsewhere_or_spelled_out_is_left_alone(tmp_path):
    """
    Each definition of the snippet says why its names stay.
    """
    snippet = copied(
        snippet=AbbreviatedNameSnippet.LEFT_ALONE, to=tmp_path / "kept_names.py"
    )
    assert snippet.reported_lines(checker=AbbreviatedNameChecker()) == (
        snippet.marked_lines
    )


def test_the_description_names_each_abbreviation_and_its_word(tmp_path):
    """
    In the order the name holds them.
    """
    snippet = copied(
        snippet=AbbreviatedNameSnippet.TWO_IN_ONE_NAME, to=tmp_path / "both.py"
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
def test_the_tests_are_left_alone(tmp_path, test_file):
    """
    Whether a directory's name or the file's says they are tests.
    """
    (tmp_path / WorkspaceLocation.GIT_DIRECTORY).mkdir()
    snippet = copied(snippet=AbbreviatedNameSnippet.REPORTED, to=tmp_path / test_file)
    assert snippet.reported_code(checker=AbbreviatedNameChecker()) == []


@pytest.mark.parametrize("source_file", ["affected_tests.py", "names.py"])
def test_a_file_that_only_names_tests_is_not_one(tmp_path, source_file):
    """
    A file is a test's as pytest names them: ``test_`` first or ``_test`` last.
    """
    (tmp_path / WorkspaceLocation.GIT_DIRECTORY).mkdir()
    snippet = copied(
        snippet=AbbreviatedNameSnippet.TWO_IN_ONE_NAME, to=tmp_path / source_file
    )
    assert snippet.reported_lines(checker=AbbreviatedNameChecker()) == (
        snippet.marked_lines
    )


def test_a_link_to_a_file_outside_the_repository_is_checked(tmp_path):
    """
    The link's own place in the repository says whether it is a test's.
    """
    (tmp_path / "repository" / WorkspaceLocation.GIT_DIRECTORY).mkdir(parents=True)
    target = copied(
        snippet=AbbreviatedNameSnippet.TWO_IN_ONE_NAME, to=tmp_path / "linked.py"
    )
    link = tmp_path / "repository" / "link.py"
    link.symlink_to(target.path)
    snippet = MarkedSnippet(path=link)
    assert snippet.reported_lines(checker=AbbreviatedNameChecker()) == (
        snippet.marked_lines
    )


# %% the project's own list


def test_a_project_adds_abbreviations_and_allows_listed_ones(tmp_path):
    """
    The project's file at its repository's root changes the shipped list.
    """
    (tmp_path / WorkspaceLocation.GIT_DIRECTORY).mkdir()
    shutil.copy(
        AbbreviatedNameSnippet.PROJECT_LIST,
        tmp_path / CodeRulesProjectLocation.ABBREVIATIONS,
    )
    snippet = copied(
        snippet=AbbreviatedNameSnippet.PROJECT_NAMES,
        to=tmp_path / "package" / "project_names.py",
    )
    assert snippet.reported_lines(checker=AbbreviatedNameChecker()) == (
        snippet.marked_lines
    )
