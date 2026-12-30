"""
Tests for :mod:`basstler.code_rules.bash_by_name`: reporting commands that start bash by
its name, which Windows resolves to WSL's launcher instead of Git Bash.
"""

from __future__ import annotations

import pytest

from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_rules.bash_by_name import BashByNameChecker
from basstler.code_rules.checker import CheckerSuite
from basstler.code_rules.fixes import SourceFixer
from basstler_testing.constants.paths import BashByNameSnippet

from .marked_snippet import MarkedSnippet

# %% commands


def test_a_subprocess_call_running_bash_by_its_name_is_reported():
    """
    A command line handed to :mod:`subprocess` is reported.
    """
    snippet = MarkedSnippet(path=BashByNameSnippet.SUBPROCESS_CALL)
    assert snippet.reported_lines(checker=BashByNameChecker()) == snippet.marked_lines


def test_a_subprocess_imported_under_another_name_is_resolved():
    """
    A call is a :mod:`subprocess` call by what it imports, not by how it is spelled.
    """
    snippet = MarkedSnippet(path=BashByNameSnippet.IMPORTED_SUBPROCESS)
    assert snippet.reported_lines(checker=BashByNameChecker()) == snippet.marked_lines


def test_a_returned_command_running_bash_by_its_name_is_reported():
    """
    A command line returned for a caller to run is reported.
    """
    snippet = MarkedSnippet(path=BashByNameSnippet.RETURNED_COMMAND)
    assert snippet.reported_lines(checker=BashByNameChecker()) == snippet.marked_lines


def test_the_located_bash_and_a_tuple_of_names_are_not_reported():
    """
    The located bash is not, and neither is a tuple of names that runs nothing.
    """
    snippet = MarkedSnippet(path=BashByNameSnippet.LOCATED_BASH)
    assert snippet.reported_lines(checker=BashByNameChecker()) == snippet.marked_lines


def test_a_record_of_a_finished_run_is_not_reported():
    """
    The class :mod:`subprocess` records a finished run in takes the command line under
    the same keyword as the functions running one, and starts nothing.
    """
    snippet = MarkedSnippet(path=BashByNameSnippet.FINISHED_RUN)
    assert snippet.reported_lines(checker=BashByNameChecker()) == snippet.marked_lines


# %% what the fix leaves


@pytest.mark.parametrize(
    "snippet",
    [BashByNameSnippet.UNNAMED_ENVIRONMENT, BashByNameSnippet.RETURNED_COMMAND],
    ids=lambda snippet: snippet.stem,
)
def test_a_command_in_an_environment_the_code_does_not_name_is_left(snippet):
    """
    Where no name says which environment bash runs in, the command is reported and the
    fix changes nothing, rather than guess one.
    """
    marked = MarkedSnippet(path=snippet)
    source_file = EditablePythonSourceFile(path=snippet)

    fixed = SourceFixer(checkers=(BashByNameChecker(),)).fix_module(
        source_file=source_file
    )

    assert marked.reported_lines(checker=BashByNameChecker()) == marked.marked_lines
    assert fixed.result.code == source_file.read()


# %% this repository


def test_no_code_in_the_repository_starts_bash_by_its_name(repository_sources):
    """
    Every bash the package, its scripts and its suite start is the one
    :class:`basstler.bash.Bash` locates, so the suite passes on Windows too.
    """
    violations = CheckerSuite(checkers=(BashByNameChecker(),)).violations(
        paths=repository_sources
    )
    assert [violation.render() for violation in violations] == []
