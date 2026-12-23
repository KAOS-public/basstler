"""
The ``basstler find-work`` commands.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Annotated

from cyclopts import App, Parameter

from basstler.basstler_command import BasstlerCommand
from basstler.class_property import classproperty
from basstler.exit_codes import ExitCode
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile
from basstler.work_finding.command_findings import (
    MissingCommandFinder,
    UndocumentedCommandFinder,
)
from basstler.work_finding.definition_findings import (
    BrokenReferenceFinder,
    ErrorWithoutNextStepFinder,
    RepeatedFunctionFinder,
    UnreadSettingFinder,
    UnusedDefinitionFinder,
)
from basstler.work_finding.finding import WorkFinder, WorkSearch
from basstler.work_finding.function_runs import FunctionRuns, UntestedFunctionFinder
from basstler.work_finding.project_source import ProjectSource

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""

# %% names and statuses


class FindWorkCommand(BasstlerCommand):
    """
    The ``basstler find-work`` command group and its commands, by name.
    """

    @classproperty
    def group(cls) -> str:
        return "find-work"

    NEXT = "next"
    """
    Print the next piece of work.
    """

    LIST = "list"
    """
    Print every finding's name.
    """

    CHECK = "check"
    """
    Tell whether one finding is fixed.
    """

    RECORD = "record"
    """
    Record which functions the tests run.
    """


class FindWorkExitCode(ExitCode):
    """
    What a ``basstler find-work`` command's exit status tells a loop.
    """

    SUCCESS = 0
    """
    There is work, or the finding checked is fixed.
    """

    STILL_FOUND = 1
    """
    The finding checked is still there.
    """

    NOT_CHECKED = 2
    """
    No finder that ran is the one the finding names.
    """

    NOTHING_LEFT = 3
    """
    No finder finds anything, so a loop ends.
    """


# %% what the commands search

RunsDirectory = Annotated[Path | None, Parameter(name="--runs")]
"""
The directory ``record`` wrote to; without it, functions no test runs are not searched.
"""


def search_project(
    *,
    runs: Path | None = None,
    set_aside: Path | None = None,
    areas: tuple[str, ...] = (),
) -> WorkSearch:
    """
    :param runs: The directory the tests were recorded to.
    :param set_aside: A file holding one finding's identifier per line, not to be
        proposed again.
    :param areas: The files and directories to propose work in, the whole project when
        none are given.
    :return: The search of the working directory's project.
    """
    recorded: tuple[WorkFinder, ...] = (
        ()
        if runs is None
        else (UntestedFunctionFinder(runs=FunctionRuns(directory=runs)),)
    )
    return WorkSearch(
        project=ProjectSource(root=Path.cwd()),
        finders=(
            MissingCommandFinder(),
            UnreadSettingFinder(),
            ErrorWithoutNextStepFinder(),
            BrokenReferenceFinder(),
            UnusedDefinitionFinder(),
            RepeatedFunctionFinder(),
            *recorded,
            UndocumentedCommandFinder(),
        ),
        set_aside=frozenset(
            [] if set_aside is None else TextFile(path=set_aside).read().splitlines()
        ),
        areas=tuple(PurePosixPath(area) for area in areas) or (PurePosixPath(),),
    )


# %% the commands

find_work_app = App(
    name=FindWorkCommand.group,
    help="Find the next useful work by proof when no planned work can start.",
)
"""
The ``find-work`` command group.
"""


@find_work_app.command(name=FindWorkCommand.NEXT)
def print_next_work(
    *areas: str, runs: RunsDirectory = None, set_aside: Path | None = None
) -> FindWorkExitCode:
    """
    Print the next piece of work, or that nothing worth doing is left.

    :param areas: The files and directories to propose work in, the whole project when
        none are given.
    :param set_aside: A file holding one finding's identifier per line, not to be
        proposed again.
    """
    search = search_project(runs=runs, set_aside=set_aside, areas=areas)
    piece = search.next_piece()
    if piece is None:
        finders = ", ".join(finder.finder_name for finder in search.finders)
        logger.info("Nothing worth doing is left. Searched for: %s.", finders)
        return FindWorkExitCode.NOTHING_LEFT
    logger.info(piece.render())
    return FindWorkExitCode.SUCCESS


@find_work_app.command(name=FindWorkCommand.LIST)
def print_every_finding(
    *areas: str, runs: RunsDirectory = None, set_aside: Path | None = None
) -> FindWorkExitCode:
    """
    Print the identifier of every finding, the most useful kind first.

    :param areas: The files and directories to list findings in, the whole project when
        none are given.
    :param set_aside: A file holding one finding's identifier per line, left out.
    """
    search = search_project(runs=runs, set_aside=set_aside, areas=areas)
    identifiers = [finding.identifier for finding in search.every_finding()]
    for identifier in identifiers:
        logger.info(identifier)
    return FindWorkExitCode.SUCCESS if identifiers else FindWorkExitCode.NOTHING_LEFT


@find_work_app.command(name=FindWorkCommand.CHECK)
def check_finding(identifier: str, *, runs: RunsDirectory = None) -> FindWorkExitCode:
    """
    Report whether a finding is still there; it fails until the finding is fixed.

    :param identifier: What ``next`` prints after ``check:``.
    """
    search = search_project(runs=runs)
    finder_names = [finder.finder_name for finder in search.finders]
    if identifier.partition(":")[0] not in finder_names:
        logger.error(
            "Not checked: %s names none of the finders that ran: %s. "
            "An untested-function needs --runs.",
            identifier,
            ", ".join(finder_names),
        )
        return FindWorkExitCode.NOT_CHECKED
    for finding in search.every_finding():
        if finding.identifier == identifier:
            logger.error("Still there: %s", finding.evidence)
            return FindWorkExitCode.STILL_FOUND
    logger.info("Fixed: %s", identifier)
    return FindWorkExitCode.SUCCESS


@find_work_app.command(name=FindWorkCommand.RECORD)
def record_tests(runs: Path, *test_arguments: str) -> int:
    """
    Run the tests, adding which functions they run to a directory.

    :param runs: The directory to add to.
    :param test_arguments: What pytest is given, after ``--`` when it holds an option.
    :return: pytest's exit status.
    """
    return FunctionRuns(directory=runs).record_tests(
        root=Path.cwd(), test_arguments=test_arguments
    )
