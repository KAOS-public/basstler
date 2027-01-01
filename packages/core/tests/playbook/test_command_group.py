"""
Tests for :mod:`basstler.playbook.command_group`: running the commands of a group that is
built from their classes.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import unique

import pytest
from cyclopts import App

from basstler.basstler_command import BasstlerCommand, ExecutableCommand
from basstler.class_property import classproperty
from basstler.exit_codes import ExitCode
from basstler.playbook.command_group import CommandGroup

# %% a group of one command


class ComparisonCommand(BasstlerCommand):
    """
    The commands of the group, by name.
    """

    @classproperty
    def group(cls) -> str:
        """:return: The word invoking the command group."""
        return "comparison"

    EQUAL = "equal"
    """
    Compare two words.
    """


@unique
class ComparisonExitCode(ExitCode):
    """
    How a comparison ended.
    """

    SUCCESS = 0
    """
    The words are equal.
    """

    DIFFERENT = 3
    """
    The words differ.
    """


@dataclass(kw_only=True)
class WordComparison(ExecutableCommand):
    """
    Compare two words.
    """

    first: str
    """
    The one word.
    """

    second: str
    """
    The other word.
    """

    @classproperty
    def command_name(cls) -> ComparisonCommand:
        return ComparisonCommand.EQUAL

    def run(self) -> ComparisonExitCode:
        if self.first == self.second:
            return ComparisonExitCode.SUCCESS
        return ComparisonExitCode.DIFFERENT


@pytest.fixture
def mounted_app() -> App:
    """
    :return: An app the group is mounted on, as it is on ``basstler``.
    """
    app = App()
    app.command(
        CommandGroup.from_commands(
            summary="Compare words.", commands=(WordComparison,)
        ).app
    )
    return app


# %% running it


@pytest.mark.parametrize(
    ("second", "expected"),
    [("one", ComparisonExitCode.SUCCESS), ("two", ComparisonExitCode.DIFFERENT)],
)
def test_a_command_runs_with_its_arguments_and_ends_with_the_status_it_returns(
    mounted_app: App, second: str, expected: ComparisonExitCode
):
    """
    The words given reach the command's fields, and its status ends the process.
    """
    with pytest.raises(SystemExit) as exit_information:
        mounted_app(
            [
                ComparisonCommand.group,
                ComparisonCommand.EQUAL,
                "--first",
                "one",
                "--second",
                second,
            ]
        )

    assert exit_information.value.code == expected


@pytest.mark.parametrize(
    ("tokens", "documentation"),
    [
        ([ComparisonCommand.group, "--help"], "Compare words."),
        (
            [ComparisonCommand.group, ComparisonCommand.EQUAL, "--help"],
            "The other word.",
        ),
    ],
)
def test_the_help_shows_the_documentation_and_runs_nothing(
    mounted_app: App,
    capsys: pytest.CaptureFixture[str],
    tokens: list[str],
    documentation: str,
):
    """
    The group's summary and the docstrings of a command's fields are its help.
    """
    with pytest.raises(SystemExit) as exit_information:
        mounted_app(tokens)

    assert exit_information.value.code == ComparisonExitCode.SUCCESS
    assert documentation in capsys.readouterr().out
