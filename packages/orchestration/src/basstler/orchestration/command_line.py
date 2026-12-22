"""
The ``basstler orchestration`` commands.
"""

from __future__ import annotations

from cyclopts import App

from basstler.exit_codes import ExitCode
from basstler.orchestration.command_names import OrchestrationCommand
from basstler.orchestration.delegation import (
    CloudSession,
    Delegation,
    OrchestrationMode,
)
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
    help="Print the delegation an orchestrator session's children carry.",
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
