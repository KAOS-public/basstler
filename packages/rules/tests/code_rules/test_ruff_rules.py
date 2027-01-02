"""
Tests for :mod:`basstler.code_rules.ruff_rules`: the checkers built on ruff's lint
rules.
"""

from __future__ import annotations

import shutil
import sys
from collections.abc import Callable
from enum import StrEnum
from pathlib import Path

import pytest

from basstler.code_rules import ruff_rules
from basstler.code_rules.changed_lines import LinesChangedSince
from basstler.code_rules.checker import CheckerSuite
from basstler.code_rules.exceptions import RuffCheckFailed
from basstler.code_rules.ruff_rules import (
    CheckedModules,
    PytestPathPattern,
    RuffRule,
    RuffRuleChecker,
    RuffSetting,
)
from basstler.code_rules.rule import AgentRule
from basstler.code_rules.rules.code_quality import (
    CodeStyleRules,
    DesignPrinciplesRules,
    DocumentationRules,
    ErrorsRules,
    MethodsRules,
    MutabilityRules,
    NamingRules,
)
from basstler.git.commands import GitCommandRunner
from basstler.git.revision import UnresolvedRevision
from basstler.text_file import TextFile
from basstler_testing.constants.paths import RuffSnippet

from .marked_snippet import MarkedSnippet
from .new_repository_file import NewRepositoryFile

# %% where a snippet is checked


class CopiedModuleName(StrEnum):
    """
    The names a snippet is copied under, inside and outside a test suite.
    """

    OUTSIDE_TESTS = "module.py"
    """
    A module pytest does not collect.
    """

    TEST = "test_module.py"
    """
    A module pytest collects as a test.
    """


@pytest.fixture
def copy_snippet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Callable[[RuffSnippet, str], MarkedSnippet]:
    """
    :return: Copies a snippet under a name into an empty working directory, as the
        dataset's own directories mark every file in them as a test.
    """
    monkeypatch.chdir(tmp_path)
    return lambda snippet, name: MarkedSnippet(
        path=Path(shutil.copyfile(snippet, tmp_path / name))
    )


# %% telling test modules apart


@pytest.mark.parametrize(
    ("relative_path", "is_test_module"),
    [
        ("test/module.py", True),
        ("tests/package/module.py", True),
        ("test_module.py", True),
        ("module_test.py", True),
        ("conftest.py", True),
        ("src/module.py", False),
        ("testing/module.py", False),
        ("contest.py", False),
    ],
)
def test_a_test_module_is_told_by_the_names_on_its_path(
    relative_path: str, is_test_module: bool, tmp_path, monkeypatch
):
    """
    A test directory on the path, or a file named the way pytest collects, marks a test.
    """
    monkeypatch.chdir(tmp_path)

    assert (
        PytestPathPattern.is_test_module(path=tmp_path / relative_path)
        is is_test_module
    )


def test_directories_above_the_working_directory_do_not_mark_a_test(
    tmp_path, monkeypatch
):
    """
    A repository checked out inside a directory named ``test`` holds no test by that.
    """
    working_directory = tmp_path / "test" / "repository"
    working_directory.mkdir(parents=True)
    monkeypatch.chdir(working_directory)

    assert (
        PytestPathPattern.is_test_module(path=working_directory / "module.py") is False
    )


# %% reporting what ruff finds


def test_only_the_selected_lint_rules_are_reported(copy_snippet):
    """
    The snippet nests in four ways, of which the checker selects one.
    """
    snippet = copy_snippet(
        RuffSnippet.SUPERFLUOUS_NESTING, CopiedModuleName.OUTSIDE_TESTS
    )
    checker = RuffRuleChecker(lint_rules=(RuffRule.COLLAPSIBLE_IF,))

    assert [
        code.splitlines()[0] for code in snippet.reported_code(checker=checker)
    ] == ["if first:  # violation"]


def test_a_violation_names_the_lint_rule_ruff_reports(copy_snippet):
    """
    The description ends in the code of the lint rule, so it can be looked up.
    """
    snippet = copy_snippet(RuffSnippet.ASSERTION, CopiedModuleName.OUTSIDE_TESTS)
    checker = RuffRuleChecker(lint_rules=(RuffRule.ASSERT,))

    [violation] = checker.violations(path=snippet.path)

    assert violation.description.endswith(f"(ruff {RuffRule.ASSERT})")


@pytest.mark.parametrize(
    ("settings", "reports_the_marked_lines"),
    [((), False), ((RuffSetting.PROTOCOL_BANNED,), True)],
)
def test_a_setting_configures_its_lint_rule(
    settings: tuple[RuffSetting, ...], reports_the_marked_lines: bool, copy_snippet
):
    """
    Ruff bans no module or member until a setting names one.
    """
    snippet = copy_snippet(
        RuffSnippet.PROTOCOL_INTERFACE, CopiedModuleName.OUTSIDE_TESTS
    )
    checker = RuffRuleChecker(lint_rules=(RuffRule.BANNED_API,), settings=settings)

    assert snippet.reported_lines(checker=checker) == (
        snippet.marked_lines if reports_the_marked_lines else []
    )


@pytest.mark.parametrize("setting", RuffSetting)
def test_ruff_accepts_every_setting(setting: RuffSetting, copy_snippet):
    """
    A setting ruff does not know makes it exit with an error.
    """
    snippet = copy_snippet(RuffSnippet.ASSERTION, CopiedModuleName.OUTSIDE_TESTS)
    checker = RuffRuleChecker(lint_rules=(RuffRule.ASSERT,), settings=(setting,))

    assert snippet.reported_lines(checker=checker) == snippet.marked_lines


def test_ruff_knows_every_lint_rule(copy_snippet):
    """
    Ruff exits with an error for a code it does not know.
    """
    snippet = copy_snippet(RuffSnippet.ASSERTION, CopiedModuleName.OUTSIDE_TESTS)
    checker = RuffRuleChecker(
        lint_rules=tuple(RuffRule), settings=(RuffSetting.PREVIEW_ENABLED,)
    )

    assert snippet.reported_lines(checker=checker) == snippet.marked_lines


@pytest.mark.parametrize(
    ("modules", "name"),
    [
        (CheckedModules.OUTSIDE_TESTS, CopiedModuleName.TEST),
        (CheckedModules.TESTS, CopiedModuleName.OUTSIDE_TESTS),
    ],
)
def test_a_module_the_rule_does_not_cover_is_not_checked(
    modules: CheckedModules, name: CopiedModuleName, copy_snippet
):
    """
    An ``assert`` goes unreported where the checker does not look.
    """
    snippet = copy_snippet(RuffSnippet.ASSERTION, name)
    checker = RuffRuleChecker(lint_rules=(RuffRule.ASSERT,), modules=modules)

    assert snippet.reported_code(checker=checker) == []


def test_a_finding_marked_as_a_deliberate_exception_is_not_reported(copy_snippet):
    """
    Ruff's own comment for the lint rule's code suppresses the finding.
    """
    snippet = copy_snippet(
        RuffSnippet.SUPPRESSED_FINDING, CopiedModuleName.OUTSIDE_TESTS
    )
    checker = RuffRuleChecker(lint_rules=(RuffRule.COLLAPSIBLE_IF,))

    assert snippet.reported_code(checker=checker) == []


def test_a_failing_ruff_run_raises(copy_snippet, monkeypatch):
    """
    A program that rejects ruff's arguments stands in for a ruff that cannot run.
    """
    snippet = copy_snippet(RuffSnippet.ASSERTION, CopiedModuleName.OUTSIDE_TESTS)
    monkeypatch.setattr(ruff_rules, "find_ruff_bin", lambda: sys.executable)
    checker = RuffRuleChecker(lint_rules=(RuffRule.ASSERT,))

    with pytest.raises(RuffCheckFailed):
        list(checker.violations(path=snippet.path))


# %% findings a change elsewhere in the file causes


@pytest.mark.parametrize(
    ("rule", "snippet", "written", "rewritten", "is_reported"),
    [
        (
            CodeStyleRules.NO_RUNTIME_IMPORTS_UNDER_TYPE_CHECKING,
            RuffSnippet.ANNOTATION_ONLY_IMPORT,
            "return directory",
            "return Path(directory)",
            True,
        ),
        (
            CodeStyleRules.NO_RUNTIME_IMPORTS_UNDER_TYPE_CHECKING,
            RuffSnippet.IMPORT_BEHIND_OTHER_LETTERS,
            "return width",
            "return Width(width)",
            True,
        ),
        (
            CodeStyleRules.NO_RUNTIME_IMPORTS_UNDER_TYPE_CHECKING,
            RuffSnippet.TYPE_CHECKING_RUNTIME_IMPORT,
            "return value / 2",
            "return value / 3",
            False,
        ),
        (
            CodeStyleRules.NO_RUNTIME_IMPORTS_UNDER_TYPE_CHECKING,
            RuffSnippet.TYPE_CHECKING_RUNTIME_IMPORT,
            "def working_directory() -> Path:",
            "def current_directory() -> Path:",
            False,
        ),
        (
            MethodsRules.NO_SUPERFLUOUS_NESTING,
            RuffSnippet.BRANCH_FALLING_THROUGH,
            "result = -1",
            "return -1",
            True,
        ),
        (
            MethodsRules.NO_SUPERFLUOUS_NESTING,
            RuffSnippet.SUPERFLUOUS_NESTING,
            "        return 1",
            "        return 2",
            False,
        ),
    ],
)
def test_a_finding_is_reported_when_the_change_causes_it(
    rule: AgentRule,
    snippet: RuffSnippet,
    written: str,
    rewritten: str,
    is_reported: bool,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    Ruff places these findings on lines the change does not touch; code that broke the
    rule before the change is not reported.
    """
    path = NewRepositoryFile(source=snippet).commit_into(directory=tmp_path)
    monkeypatch.chdir(tmp_path)
    source = TextFile(path=path).read()
    TextFile(path=path).write(text=source.replace(written, rewritten, 1))
    suite = CheckerSuite(
        checkers=(rule.checker,),
        changed_lines=LinesChangedSince(
            git=GitCommandRunner(working_directory=tmp_path),
            revision=UnresolvedRevision.head,
        ),
    )

    assert bool(suite.violations(paths=[path])) is is_reported


# %% the rules ruff enforces


@pytest.mark.parametrize(
    ("rule", "snippet"),
    [
        (
            CodeStyleRules.NO_RUNTIME_IMPORTS_UNDER_TYPE_CHECKING,
            RuffSnippet.TYPE_CHECKING_RUNTIME_IMPORT,
        ),
        (DesignPrinciplesRules.NO_PROTOCOLS, RuffSnippet.PROTOCOL_INTERFACE),
        (DocumentationRules.NO_COMMENTED_OUT_CODE, RuffSnippet.COMMENTED_OUT_CODE),
        (ErrorsRules.WORD_MESSAGES_IN_THE_EXCEPTION, RuffSnippet.VANILLA_EXCEPTIONS),
        (MethodsRules.NO_SUPERFLUOUS_NESTING, RuffSnippet.SUPERFLUOUS_NESTING),
        (
            MutabilityRules.NO_MUTABLE_DATACLASS_DEFAULTS,
            RuffSnippet.MUTABLE_DATACLASS_DEFAULT,
        ),
        (NamingRules.NO_REBOUND_NAMES, RuffSnippet.REBOUND_NAMES),
    ],
)
def test_a_rule_reports_the_code_breaking_it(
    rule: AgentRule, snippet: RuffSnippet, copy_snippet
):
    """
    Each rule's checker reports exactly the marked lines of the snippet breaking it.
    """
    copied = copy_snippet(snippet, CopiedModuleName.OUTSIDE_TESTS)

    assert sorted(copied.reported_lines(checker=rule.checker)) == copied.marked_lines


def test_a_test_may_raise_a_builtin_exception(copy_snippet):
    """
    Only code outside tests is held to exceptions that word their own message.
    """
    snippet = copy_snippet(RuffSnippet.VANILLA_EXCEPTIONS, CopiedModuleName.TEST)

    assert (
        snippet.reported_code(
            checker=ErrorsRules.WORD_MESSAGES_IN_THE_EXCEPTION.checker
        )
        == []
    )
