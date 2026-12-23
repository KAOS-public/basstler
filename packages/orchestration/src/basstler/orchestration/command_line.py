"""
The ``basstler orchestration`` commands.
"""

from __future__ import annotations

from datetime import UTC, datetime

from cyclopts import App

from basstler.exit_codes import ExitCode
from basstler.orchestration.command_names import OrchestrationCommand
from basstler.orchestration.delegation import (
    CloudSession,
    Delegation,
    OrchestrationMode,
)
from basstler.orchestration.standing.orchestrator import Orchestrator
from basstler.standard_streams import StandardStreamHandler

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
    help="Print the delegation an orchestrator session's children carry, and where "
    "they stand.",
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


@orchestration_app.command(name=OrchestrationCommand.STANDING)
def print_standing() -> OrchestrationExitCode:
    """
    Print where every session the orchestrator started stands and what to do next, and
    the user's answers it has not confirmed as handled, from the results of the tools it
    called in this session.

    :return: :attr:`OrchestrationExitCode.SUCCESS`; a failure raises instead.
    """
    logger.info(Orchestrator.running().show_standing(now=datetime.now(UTC)).text)
    return OrchestrationExitCode.SUCCESS


@orchestration_app.command(name=OrchestrationCommand.HANDLED)
def confirm_handled(board: str, *item: str) -> OrchestrationExitCode:
    """
    Confirm that answers of the user were acted on, so they are no longer printed as
    new.

    :param board: The board's id, as the standing prints it.
    :param item: An item whose answer was acted on, as the standing prints it.
    :return: :attr:`OrchestrationExitCode.SUCCESS`; a failure raises instead.
    """
    Orchestrator.running().confirm_handled(board=board, item_identifiers=item)
    return OrchestrationExitCode.SUCCESS
