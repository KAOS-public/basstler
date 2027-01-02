"""
Tests for :mod:`basstler.code_rules.code_length`: how long a function's body and a
module may be.
"""

from __future__ import annotations

import os
from enum import Enum, auto
from pathlib import Path

import pytest

from basstler.code_rules.changed_lines import StagedLines
from basstler.code_rules.checker import CheckerSuite, CodeRuleChecker
from basstler.code_rules.code_length import FunctionLengthChecker, ModuleLengthChecker
from basstler.code_rules.command_line import CodeRulesExitCode, check
from basstler.code_rules.rule import AgentRule
from basstler.code_rules.rules.code_quality import DocumentationRules
from basstler.code_rules.rules.size_limits import SizeLimitsRules
from basstler.git.commands import GitCommandRunner
from basstler.git_option import GitOption
from basstler.git_subcommand import GitSubcommand
from basstler.text_file import TextFile
from basstler_testing.constants.size_limits import SizeLimitSnippet

from .marked_snippet import MarkedSnippet
from .new_repository_file import NewRepositoryFile

not_on_windows = pytest.mark.skipif(
    os.name == "nt", reason="Windows lets only some users make a link"
)
"""
Skips a test that makes a symbolic link.
"""

# %% functions


def test_a_body_over_the_limit_is_reported():
    """
    Docstrings, comments and blank lines do not count; every line of a statement does,
    and so does a decorator in the body.
    """
    snippet = MarkedSnippet(path=SizeLimitSnippet.LONG_BODIES)

    assert snippet.marked_lines != []
    assert (
        sorted(snippet.reported_lines(checker=SizeLimitsRules.SHORT_FUNCTIONS.checker))
        == snippet.marked_lines
    )


@pytest.mark.parametrize(
    ("written", "rewritten", "is_reported"),
    [
        ("def over_the_limit(size: int)", "def over_the_limit(size: float)", True),
        (
            "    size += 20\n    return size\n\n\nclass",
            "    size += 21\n    return size\n\n\nclass",
            True,
        ),
        ("    size: int,\n) ->", "    size: float,\n) ->", True),
        ("Add the numbers up to twenty.", "Add all numbers up to twenty.", False),
        ("Counts on from a size.", "Counts up from a size.", False),
    ],
)
def test_a_change_to_a_long_function_s_code_reports_it(
    written: str, rewritten: str, is_reported: bool, tmp_path
):
    """
    A change of one word in its signature or body is enough, one in its docstring or
    beside it is not.
    """
    path = NewRepositoryFile(source=SizeLimitSnippet.LONG_BODIES).commit_into(
        directory=tmp_path
    )
    source = TextFile(path=path).read()
    assert source.count(written) == 1

    TextFile(path=path).write(text=source.replace(written, rewritten))

    assert is_staged_file_reported(path=path, checker=FunctionLengthChecker()) is (
        is_reported
    )


@pytest.mark.parametrize(
    ("lines_over_the_intended", "names_the_intended"), [(0, False), (1, True)]
)
def test_the_length_to_aim_for_is_named_only_below_the_limit(
    lines_over_the_intended: int, names_the_intended: bool
):
    """
    A limit that is the length to aim for already says it.
    """
    intended_lines = FunctionLengthChecker.intended_lines
    checker = FunctionLengthChecker(most_lines=intended_lines + lines_over_the_intended)

    assert (f"aim for {intended_lines}" in checker.statement) is names_the_intended


# %% modules


class GrowthOutcome(Enum):
    """
    What the check makes of a module's new length.
    """

    UNMENTIONED = auto()
    """
    Nothing is printed.
    """

    PRINTED = auto()
    """
    The growth is printed and does not fail the check.
    """

    FAILING = auto()
    """
    The module is a finding.
    """


def documented_module(*, name: str, line_count: int) -> str:
    """
    :param name: What every statement names.
    :param line_count: How many lines the module has.
    :return: A module that breaks no rule but for its length.
    """
    docstring = '"""\nSizes.\n"""\n'
    return docstring + f"del {name}\n" * (line_count - len(docstring.splitlines()))


@pytest.mark.parametrize(
    ("lines_over_the_limit_before", "lines_over_the_limit_after", "growth"),
    [
        (-1, 0, GrowthOutcome.UNMENTIONED),
        (0, 0, GrowthOutcome.UNMENTIONED),
        (-1, 1, GrowthOutcome.FAILING),
        (0, 1, GrowthOutcome.FAILING),
        (1, 2, GrowthOutcome.PRINTED),
        (100, 101, GrowthOutcome.PRINTED),
        (100, 100, GrowthOutcome.UNMENTIONED),
        (100, 90, GrowthOutcome.UNMENTIONED),
    ],
)
def test_only_a_change_that_takes_a_module_past_the_limit_fails_the_check(
    lines_over_the_limit_before: int,
    lines_over_the_limit_after: int,
    growth: GrowthOutcome,
    tmp_path,
    monkeypatch,
    capsys,
):
    """
    Every statement is rewritten, so that only the number of lines tells the cases
    apart; growth of a module that was too long before is printed.
    """
    most_lines = ModuleLengthChecker.most_lines
    before = most_lines + lines_over_the_limit_before
    after = most_lines + lines_over_the_limit_after
    path = commit_lines(
        text=documented_module(name="first", line_count=before), directory=tmp_path
    )
    monkeypatch.chdir(path.parent)

    TextFile(path=path).write(text=documented_module(name="second", line_count=after))
    stage_everything(repository=path.parent)

    exit_code = check()
    printed = capsys.readouterr()
    assert printed.out == ""
    match growth:
        case GrowthOutcome.UNMENTIONED:
            assert exit_code == CodeRulesExitCode.SUCCESS
            assert printed.err == ""
        case GrowthOutcome.PRINTED:
            [line] = printed.err.splitlines()
            assert exit_code == CodeRulesExitCode.SUCCESS
            assert line.startswith("Not failing the check: ")
            assert f"{path.name} " in line
            assert f"from {before} to {after} lines" in line
        case GrowthOutcome.FAILING:
            [violation] = ModuleLengthChecker().violations(path=path)
            assert exit_code == CodeRulesExitCode.CHANGES_NEEDED
            assert violation.render() in printed.err.splitlines()


def test_printed_growth_hides_no_finding(tmp_path, monkeypatch, capsys):
    """
    A function without a docstring added to a module that was too long fails the check.
    """
    line_count = ModuleLengthChecker.most_lines + 1
    source = documented_module(name="first", line_count=line_count)
    path = commit_lines(text=source, directory=tmp_path)
    monkeypatch.chdir(path.parent)

    TextFile(path=path).write(text=f"{source}def undocumented(): ...\n")
    stage_everything(repository=path.parent)

    assert check() == CodeRulesExitCode.CHANGES_NEEDED
    printed = capsys.readouterr().err.splitlines()
    [finding] = DocumentationRules.DOCUMENT_EVERY_CONSTRUCT.checker.violations(
        path=path
    )
    assert finding.render() in printed
    assert any(
        f"from {line_count} to {line_count + 1} lines" in line for line in printed
    )


@pytest.mark.parametrize(
    ("lines_added_after_the_move", "is_reported"), [(0, False), (1, True)]
)
def test_a_moved_module_is_compared_with_itself_before_the_move(
    lines_added_after_the_move: int, is_reported: bool, tmp_path
):
    """
    Its lines are not new ones of the file it is moved to.
    """
    checker = ModuleLengthChecker()
    path = commit_lines(text="first = 1\n" * checker.most_lines, directory=tmp_path)

    moved = path.rename(path.with_name("moved.py"))
    source = TextFile(path=moved)
    source.write(text=source.read() + "second = 2\n" * lines_added_after_the_move)

    assert is_staged_file_reported(path=moved, checker=checker) is is_reported


def test_a_new_module_over_the_limit_is_reported(tmp_path):
    """
    A file the change adds had no lines before it.
    """
    checker = ModuleLengthChecker()
    path = commit_lines(text="first = 1\n", directory=tmp_path)
    added = path.with_name("added.py")
    assert not added.exists()

    TextFile(path=added).write(text="second = 2\n" * (checker.most_lines + 1))

    assert is_staged_file_reported(path=added, checker=checker)


@pytest.mark.parametrize(
    ("first_lines", "last_lines", "growth"),
    [
        ("first = 2\n", "last = 1\n", 0),
        ("", "last = 1\n" * 2, 0),
        ("", "last = 1\n" * 3, 1),
        ("first = 1\n" * 2, "last = 1\n" * 2, 2),
        ("", "", -2),
    ],
)
def test_growth_is_counted_over_every_block_a_change_replaces(
    first_lines: str, last_lines: str, growth: int, tmp_path
):
    """
    One line replaced by another is no growth, and lines added in one place make up for
    those removed in another.
    """
    between = "between = 1\n" * 3
    path = commit_lines(text=f"first = 1\n{between}last = 1\n", directory=tmp_path)

    TextFile(path=path).write(text=f"{first_lines}{between}{last_lines}")
    git = stage_everything(repository=path.parent)

    assert StagedLines(git=git).find_line_growth(path=path) == growth


def test_a_long_class_moved_into_a_module_makes_it_longer(tmp_path):
    """
    Moved code is not reported for other rules, yet it takes up the module's lines.
    """
    checker = ModuleLengthChecker()
    long_class = "class Sizes:\n" + "    size = 1\n" * checker.most_lines
    path = commit_lines(text=f"first = 1\n{long_class}", directory=tmp_path)
    target = path.with_name("target.py")

    TextFile(path=path).write(text="first = 1\n")
    TextFile(path=target).write(text=long_class)

    assert is_staged_file_reported(path=target, checker=checker)


@pytest.mark.parametrize(
    "line", ["first = 1  # \f\n", "first = 1  # \u2028\n", "first = 1\r\n"]
)
def test_lines_are_counted_as_git_counts_them(line: str, tmp_path):
    """
    Only a line feed ends a line, not every character that Python splits a text at.
    """
    checker = ModuleLengthChecker()
    path = tmp_path / "module.py"
    TextFile(path=path).write(text=line * checker.most_lines)
    assert list(checker.violations(path=path)) == []

    TextFile(path=path).write(text=line * (checker.most_lines + 1))

    assert [violation.last_line for violation in checker.violations(path=path)] == [
        checker.most_lines + 1
    ]


@not_on_windows
def test_a_link_to_a_long_module_is_not_reported(tmp_path):
    """
    The module is reported where it is.
    """
    checker = ModuleLengthChecker()
    path = tmp_path / "module.py"
    TextFile(path=path).write(text="first = 1\n" * (checker.most_lines + 1))
    link = tmp_path / "link.py"
    link.symlink_to(path)

    assert any(checker.violations(path=path))
    assert not any(checker.violations(path=link))


@not_on_windows
@pytest.mark.parametrize("since", [None, "HEAD"])
@pytest.mark.parametrize("lines_over_the_limit", [1, 100])
def test_a_new_link_to_a_long_module_is_no_change_to_it(
    lines_over_the_limit: int, since: str | None, tmp_path, monkeypatch, capsys
):
    """
    The line git shows for the link is no line of the module, which is as long as it
    was.
    """
    line_count = ModuleLengthChecker.most_lines + lines_over_the_limit
    path = commit_lines(
        text=documented_module(name="first", line_count=line_count), directory=tmp_path
    )
    monkeypatch.chdir(path.parent)
    link = path.with_name("link.py")
    assert not link.exists()

    link.symlink_to(path.name)
    git = stage_everything(repository=path.parent)

    assert StagedLines(git=git).earlier_files == [link.name]
    assert check(since=since) == CodeRulesExitCode.SUCCESS
    assert path.name not in capsys.readouterr().err


@not_on_windows
def test_a_change_named_through_a_linked_folder_is_checked(
    tmp_path, monkeypatch, capsys
):
    """
    The module is the one that changed, whichever way its path leads there.
    """
    most_lines = ModuleLengthChecker.most_lines
    source = documented_module(name="first", line_count=most_lines)
    path = commit_lines(text=source, directory=tmp_path)
    monkeypatch.chdir(path.parent)
    linked_folder = path.parent / "linked"
    linked_folder.symlink_to(path.parent)
    named = linked_folder / path.name
    assert check((named,)) == CodeRulesExitCode.SUCCESS

    TextFile(path=path).write(text=f"{source}def undocumented(): ...\n")
    stage_everything(repository=path.parent)
    capsys.readouterr()

    assert check((named,)) == CodeRulesExitCode.CHANGES_NEEDED
    printed = capsys.readouterr().err.splitlines()
    for checker in (
        ModuleLengthChecker(),
        DocumentationRules.DOCUMENT_EVERY_CONSTRUCT.checker,
    ):
        [finding] = checker.violations(path=named)
        assert finding.render() in printed


@not_on_windows
def test_growth_is_found_in_a_repository_reached_through_a_link(tmp_path):
    """
    A module has one growth, whichever way git is led to its repository.
    """
    path = commit_lines(text="first = 1\n", directory=tmp_path)
    linked_repository = tmp_path / "linked"
    linked_repository.symlink_to(path.parent)
    git = GitCommandRunner(working_directory=linked_repository)
    assert StagedLines(git=git).find_line_growth(path=path) == 0

    TextFile(path=path).write(text="first = 1\n" * 3)
    stage_everything(repository=path.parent)

    assert StagedLines(git=git).find_line_growth(path=path) == 2


# %% the modules the limits hold in


@pytest.mark.parametrize(
    "rule", [SizeLimitsRules.SHORT_FUNCTIONS, SizeLimitsRules.SHORT_MODULES]
)
def test_a_test_module_may_be_longer(rule: AgentRule, tmp_path, monkeypatch):
    """
    The same long code is reported in any other module.
    """
    monkeypatch.chdir(tmp_path)
    long_body = "    size = 1\n" * (ModuleLengthChecker.most_lines + 1)
    module, test_module = Path("module.py"), Path("test_module.py")
    for path in (module, test_module):
        TextFile(path=path).write(text="def set_size():\n" + long_body)

    assert any(rule.checker.violations(path=module))
    assert not any(rule.checker.violations(path=test_module))


# %% the change a file is checked in


def commit_lines(*, text: str, directory: Path) -> Path:
    """
    :param text: The content of a module.
    :param directory: An empty directory.
    :return: The module, committed in a repository below it.
    """
    source = directory / "source.py"
    TextFile(path=source).write(text=text)
    repository = directory / "repository"
    repository.mkdir()
    return NewRepositoryFile(source=source).commit_into(directory=repository)


def stage_everything(*, repository: Path) -> GitCommandRunner:
    """
    :param repository: A repository's root, whose every change is staged.
    :return: What runs git in it.
    """
    git = GitCommandRunner(working_directory=repository)
    git.run(GitSubcommand.ADD, GitOption.ALL_CHANGES)
    return git


def is_staged_file_reported(*, path: Path, checker: CodeRuleChecker) -> bool:
    """
    :param path: A changed file in a repository's root.
    :return: Whether *checker* reports it once every change is staged.
    """
    git = stage_everything(repository=path.parent)
    suite = CheckerSuite(checkers=(checker,), changed_lines=StagedLines(git=git))
    return bool(suite.violations(paths=[path]))
