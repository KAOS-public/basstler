"""
The ``basstler orchestration`` commands.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Annotated

from cyclopts import App, Parameter, validators

from basstler.exit_codes import ExitCode
from basstler.orchestration.command_names import OrchestrationCommand
from basstler.orchestration.delegation import (
    CloudSession,
    Delegation,
    OrchestrationMode,
)
from basstler.orchestration.inbox.board_reading import BoardExport
from basstler.orchestration.inbox.inbox import Inbox
from basstler.orchestration.inbox.page import InboxPage
from basstler.orchestration.inbox.review_sizes import ReviewSizes
from basstler.orchestration.inbox.urgency import UrgencyRule
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""

# %% exit statuses


class OrchestrationExitCode(ExitCode):
    """
    What a ``basstler orchestration`` command's exit status means.
    """

    SUCCESS = 0
    """
    The command did what it was asked.
    """


# %% the commands

orchestration_app = App(
    name=OrchestrationCommand.group,
    help="Start an orchestrator's sessions, and read what several orchestrators ask.",
)
"""
The ``orchestration`` command group.
"""


@orchestration_app.command(name=OrchestrationCommand.DELEGATION)
def print_delegation(
    orchestrator_session: str,
    *,
    reserved_decision: tuple[str, ...] = (),
    mode: OrchestrationMode = OrchestrationMode.PRODUCTION,
) -> OrchestrationExitCode:
    """
    Print the delegation to append to the system prompt of a session the orchestrator
    starts.

    :param orchestrator_session: The orchestrator session's id.
    :param reserved_decision: A decision the project reserves to the user beyond the
        built-in ones; repeatable.
    :param mode: The orchestration's mode.
    :return: :attr:`OrchestrationExitCode.SUCCESS`; a failure raises instead.
    """
    logger.info(
        Delegation(
            orchestrator=CloudSession(identifier=orchestrator_session),
            project_reserved_decisions=reserved_decision,
            mode=mode,
        ).system_prompt_text
    )
    return OrchestrationExitCode.SUCCESS


@orchestration_app.command(name=OrchestrationCommand.INBOX)
def print_inbox(
    folder: Path,
    *more_folders: Path,
    output: Path = Path("inbox.html"),
    today: date | None = None,
    lines_per_minute: Annotated[
        float, Parameter(validator=validators.Number(gt=0))
    ] = UrgencyRule.changed_lines_per_minute,
    details: bool = False,
    sizes_from_github: bool = True,
) -> OrchestrationExitCode:
    """
    Write one page with everything several orchestrators' boards ask of you, the most
    urgent first, and print why some of their rows could not be used.

    :param folder: A folder of exported boards, one folder a board, holding its
        collections as board, items, map and answers with .jsonl or .json.
    :param more_folders: More such folders.
    :param output: The page to write.
    :param today: The day waiting times are counted to, today by default.
    :param lines_per_minute: How many changed lines you review in a minute.
    :param details: Print each row that could not be used, not one line for each cause.
    :param sizes_from_github: Ask GitHub how many lines a pull request changes whose
        board does not say it.
    :return: :attr:`OrchestrationExitCode.SUCCESS`; a failure raises instead.
    """
    boards = BoardExport(folders=(folder, *more_folders)).boards()
    if sizes_from_github:
        boards = ReviewSizes.from_environment().completed(boards=boards)
    inbox = Inbox.from_boards(
        boards=boards,
        rule=UrgencyRule(changed_lines_per_minute=lines_per_minute),
        today=today or date.today(),
    )
    TextFile(path=output).write(text=InboxPage(inbox=inbox).html)
    for problem in inbox.problems if details else inbox.problem_groups:
        logger.info(str(problem))
    for path in inbox.unread_files:
        logger.info(f"{path.as_posix()}: not read, it names none of the collections")
    lower_bound = "at least " if inbox.unknown_count else ""
    logger.info(
        f"need you: {lower_bound}{len(inbox.matters)}, stuck for another reason: "
        f"{len(inbox.standing)}, answered already: {len(inbox.answered)}"
    )
    logger.info(output.as_posix())
    return OrchestrationExitCode.SUCCESS
