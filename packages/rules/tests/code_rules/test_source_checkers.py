"""
Tests for the checkers built on :mod:`basstler.code_rules.source_checker`, each on a
small repository that marks the lines to report.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from basstler.code_rules.abbreviated_name import AbbreviatedNameChecker
from basstler.code_rules.forwarding_method import ForwardingMethodChecker
from basstler.code_rules.hand_written_conversion import HandWrittenConversionChecker
from basstler.code_rules.mechanism_word_name import MechanismWordNameChecker
from basstler.code_rules.method_ignores_self import MethodIgnoresSelfChecker
from basstler.code_rules.nested_main_branch import NestedMainBranchChecker
from basstler.code_rules.primitive_for_concept import PrimitiveForConceptChecker
from basstler.code_rules.source_checker import SurveyedChecker
from basstler.code_rules.value_stored_twice import ValueStoredTwiceChecker
from basstler.git.commands import GitCommandRunner

from basstler_testing.constants.paths import SourceRuleRepository

from .marked_snippet import MarkedSnippet

# %% a repository for each checker

CHECKERS = (
    AbbreviatedNameChecker(),
    ForwardingMethodChecker(),
    HandWrittenConversionChecker(),
    MechanismWordNameChecker(),
    MethodIgnoresSelfChecker(),
    NestedMainBranchChecker(),
    PrimitiveForConceptChecker(),
    ValueStoredTwiceChecker(),
)
"""
The checkers tested.
"""


@pytest.fixture
def repository(checker: SurveyedChecker, tmp_path: Path) -> Path:
    """
    :return: A repository tracking the files marked for the checker, those ruff would
        rewrite being stored as text.
    """
    directory = tmp_path / "repository"
    shutil.copytree(SourceRuleRepository.DIRECTORY / checker.rule_name, directory)
    for source in directory.rglob("*.txt"):
        source.rename(source.with_suffix(".py"))
    git = GitCommandRunner(working_directory=directory)
    git.run("init", "--quiet")
    git.run("add", ".")
    return directory


# %% finding the violations


@pytest.mark.parametrize("checker", CHECKERS, ids=lambda checker: checker.rule_name)
def test_the_marked_lines_and_no_others_are_reported(checker, repository):
    """
    Every file is read with the others of its repository.
    """
    snippets = {path: MarkedSnippet(path=path) for path in repository.rglob("*.py")}
    reported = {
        path.name: sorted(snippet.reported_lines(checker=checker))
        for path, snippet in snippets.items()
    }
    assert reported == {
        path.name: snippet.marked_lines for path, snippet in snippets.items()
    }


@pytest.mark.parametrize("checker", CHECKERS, ids=lambda checker: checker.rule_name)
def test_every_repository_holds_a_violation(checker, repository):
    """
    A repository without a mark would let a checker that reports nothing pass.
    """
    assert any(
        MarkedSnippet(path=path).marked_lines for path in repository.rglob("*.py")
    )
