"""
Tests for :mod:`basstler.code_rules.rules.size_limits`: the limits a changed function
keeps to.
"""

from __future__ import annotations

import pytest

from basstler.code_rules.changed_lines import StagedLines
from basstler.code_rules.checker import CheckerSuite
from basstler.code_rules.rule import AgentRule
from basstler.code_rules.ruff_command_line import FunctionLimit
from basstler.code_rules.rules.size_limits import SizeLimitsRules
from basstler.git.commands import GitCommandRunner
from basstler.git_subcommand import GitSubcommand
from basstler.text_file import TextFile
from basstler_testing.constants.size_limits import SizeLimitSnippet

from .marked_snippet import MarkedSnippet
from .new_repository_file import NewRepositoryFile

# %% which functions pass a limit


@pytest.mark.parametrize(
    ("rule", "snippet"),
    [
        (SizeLimitsRules.FEW_INPUTS, SizeLimitSnippet.MANY_INPUTS),
        (SizeLimitsRules.FEW_PATHS, SizeLimitSnippet.MANY_PATHS),
        (SizeLimitsRules.FEW_PATHS, SizeLimitSnippet.COUNTED_PATHS),
    ],
)
def test_a_function_over_a_limit_is_reported(
    rule: AgentRule, snippet: SizeLimitSnippet, tmp_path, monkeypatch
):
    """
    Each rule reports exactly the marked lines of the snippet passing its limit.
    """
    monkeypatch.chdir(tmp_path)
    copied = MarkedSnippet(
        path=NewRepositoryFile(source=snippet).stage_into(directory=tmp_path)
    )

    assert copied.marked_lines != []
    assert copied.reported_lines(checker=rule.checker) == copied.marked_lines


@pytest.mark.parametrize(
    ("rule", "snippet", "is_reported"),
    [
        (SizeLimitsRules.FEW_INPUTS, SizeLimitSnippet.MANY_INPUTS, False),
        (SizeLimitsRules.FEW_PATHS, SizeLimitSnippet.MANY_PATHS, True),
    ],
)
def test_pytest_chooses_the_inputs_of_a_test_module_but_not_its_paths(
    rule: AgentRule, snippet: SizeLimitSnippet, is_reported: bool, tmp_path, monkeypatch
):
    """
    A test takes one input for each fixture and each value of its cases.
    """
    monkeypatch.chdir(tmp_path)
    path = NewRepositoryFile(source=snippet, name="test_module.py").stage_into(
        directory=tmp_path
    )

    assert any(rule.checker.violations(path=path)) is is_reported


@pytest.mark.parametrize(
    ("rule", "limit"),
    [
        (SizeLimitsRules.FEW_INPUTS, FunctionLimit.INPUTS),
        (SizeLimitsRules.FEW_PATHS, FunctionLimit.PATHS),
    ],
)
def test_a_rule_states_the_limit_it_is_checked_with(
    rule: AgentRule, limit: FunctionLimit
):
    """
    Ruff is configured with the number the rule's text names.
    """
    [setting] = rule.checker.settings

    assert setting.endswith(f"= {limit}")
    assert f"at most {limit} " in rule.statement


# %% which changes touch a function


@pytest.mark.parametrize(
    ("written", "rewritten", "is_reported"),
    [
        ("sizes: tuple[int, ...]", "sizes: tuple[int]", True),
        ("count += 3", "count += 4", True),
        ("return count", "return count + 1", True),
        ("return label[:3]", "return label[:2]", True),
        ('"empty"', '"blank"', True),
        ("lru_cache(maxsize=8)", "lru_cache(maxsize=9)", False),
        ("Count the sizes", "Count all sizes", False),
        ("Keep the first letters", "Keep three letters", False),
        ("Cuts a label", "Shortens a label", False),
        ("return sum(sizes)", "return sum(sizes) + 1", False),
        ('return "huge"', 'return "vast"', False),
    ],
)
def test_a_change_touches_a_function_in_its_signature_and_body(
    written: str, rewritten: str, is_reported: bool, tmp_path, monkeypatch
):
    """
    Neither its decorators, nor a docstring in it, nor the functions beside it are the
    function's own code.
    """
    monkeypatch.chdir(tmp_path)
    path = NewRepositoryFile(source=SizeLimitSnippet.MANY_PATHS).commit_into(
        directory=tmp_path
    )
    git = GitCommandRunner(working_directory=tmp_path)
    suite = CheckerSuite(
        checkers=(SizeLimitsRules.FEW_PATHS.checker,),
        changed_lines=StagedLines(git=git),
    )
    source = TextFile(path=path).read()
    assert source.count(written) == 1

    TextFile(path=path).write(text=source.replace(written, rewritten))
    git.run(GitSubcommand.ADD, path.name)

    assert bool(suite.violations(paths=[path])) is is_reported
