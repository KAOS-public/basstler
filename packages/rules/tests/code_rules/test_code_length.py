"""
Tests for :mod:`basstler.code_rules.code_length`: how long a function's body and a
module may be.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from basstler.code_rules.changed_lines import StagedLines
from basstler.code_rules.checker import CheckerSuite, CodeRuleChecker
from basstler.code_rules.code_length import FunctionLengthChecker, ModuleLengthChecker
from basstler.code_rules.command_line import CheckNotice, CodeRulesExitCode, check
from basstler.code_rules.rule import AgentRule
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


@pytest.mark.parametrize(
    ("lines_over_the_limit_before", "lines_over_the_limit_after", "is_reported"),
    [
        (-1, 0, False),
        (0, 0, False),
        (0, 1, True),
        (2, 3, True),
        (2, 2, False),
        (2, 1, False),
    ],
)
def test_a_module_over_the_limit_is_reported_when_it_grows(
    lines_over_the_limit_before: int,
    lines_over_the_limit_after: int,
    is_reported: bool,
    tmp_path,
):
    """
    Every line is rewritten, so that only the number of lines tells the cases apart.
    """
    checker = ModuleLengthChecker()
    path = commit_lines(
        text="first = 1\n" * (checker.most_lines + lines_over_the_limit_before),
        directory=tmp_path,
    )

    TextFile(path=path).write(
        text="second = 2\n" * (checker.most_lines + lines_over_the_limit_after)
    )

    assert is_staged_file_reported(path=path, checker=checker) is is_reported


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
    path = commit_lines(
        text="first = 1\n" * (checker.most_lines + 1), directory=tmp_path
    )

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
    ("first_line", "last_line", "is_reported"),
    [
        ("first = 2\n", "last = 1\n", False),
        ("", "last = 1\n" * 2, False),
        ("", "last = 1\n" * 3, True),
        ("first = 1\n" * 2, "", False),
    ],
)
def test_growth_is_counted_over_every_block_a_change_replaces(
    first_line: str, last_line: str, is_reported: bool, tmp_path
):
    """
    One line replaced by another is no growth, and lines added in one place make up for
    those removed in another.
    """
    checker = ModuleLengthChecker()
    between = "between = 1\n" * checker.most_lines
    path = commit_lines(text=f"first = 1\n{between}last = 1\n", directory=tmp_path)

    TextFile(path=path).write(text=f"{first_line}{between}{last_line}")

    assert is_staged_file_reported(path=path, checker=checker) is is_reported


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


@pytest.mark.parametrize("new_line_count", [2, 1])
def test_an_edit_that_lengthens_no_module_is_not_counted_as_moved_code(
    new_line_count: int, tmp_path, monkeypatch, capsys
):
    """
    Nothing is said of a long module whose two lines are replaced by as many or fewer.
    """
    checker = ModuleLengthChecker()
    source = '"""\nSizes.\n"""\n' + "del first\n" * checker.most_lines
    path = commit_lines(text=source, directory=tmp_path)
    monkeypatch.chdir(path.parent)

    TextFile(path=path).write(
        text=source.replace("del first\n" * 2, "del second\n" * new_line_count, 1)
    )
    stage_everything(repository=path.parent)

    assert any(checker.violations(path=path))
    assert check() == CodeRulesExitCode.SUCCESS
    assert CheckNotice.MOVED_VIOLATIONS_LEFT_OUT % 1 not in capsys.readouterr().out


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
