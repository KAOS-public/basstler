"""
The ``basstler orchestration`` commands.
"""

from __future__ import annotations

from pathlib import Path

from cyclopts import App

from basstler.exit_codes import ExitCode
from basstler.orchestration.command_names import OrchestrationCommand
from basstler.orchestration.delegation import (
    CloudSession,
    Delegation,
    OrchestrationMode,
)
from basstler.orchestration.mode_setting import (
    OrchestrationModeSetting,
    OrchestrationModeStore,
)
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(__name__)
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
    help="Print the delegation an orchestrator session's children carry, and set its mode.",
)
"""
The ``orchestration`` command group.
"""


@orchestration_app.command(name=OrchestrationCommand.DELEGATION)
def print_delegation(
    orchestrator_session: str,
    *,
    reserved_decision: tuple[str, ...] = (),
    mode: OrchestrationMode | None = None,
) -> OrchestrationExitCode:
    """
    Print the delegation to append to the system prompt of a session the orchestrator
    starts.

    :param orchestrator_session: The orchestrator session's id.
    :param reserved_decision: A decision the project reserves to the user beyond the
        built-in ones; repeatable.
    :param mode: The orchestration's mode; the repository's setting when not given.
    :return: :attr:`OrchestrationExitCode.SUCCESS`; a failure raises instead.
    """
    orchestrator = CloudSession(orchestrator_session)
    mode_in_force = (
        OrchestrationModeStore.from_project_root(Path.cwd()).mode_in_force()
        if mode is None
        else mode
    )
    logger.info(
        Delegation(
            orchestrator, reserved_decision, mode=mode_in_force
        ).system_prompt_text
    )
    return OrchestrationExitCode.SUCCESS


@orchestration_app.command(name=OrchestrationCommand.SHOW_MODE)
def show_mode() -> OrchestrationExitCode:
    """
    Print the orchestration mode the repository's notes branch sets.

    :return: :attr:`OrchestrationExitCode.SUCCESS`; a failure raises instead.
    """
    logger.info(OrchestrationModeStore.from_project_root(Path.cwd()).mode_in_force())
    return OrchestrationExitCode.SUCCESS


@orchestration_app.command(name=OrchestrationCommand.SET_MODE)
def set_mode(mode: OrchestrationMode) -> OrchestrationExitCode:
    """
    Set the repository's orchestration mode, which applies where a command names none,
    and push the notes branch.

    :param mode: The mode to set.
    :return: :attr:`OrchestrationExitCode.SUCCESS`; a failure raises instead.
    """
    OrchestrationModeStore.from_project_root(Path.cwd()).write(
        OrchestrationModeSetting(mode), f"Set the orchestration mode to {mode}"
    )
    return OrchestrationExitCode.SUCCESS
