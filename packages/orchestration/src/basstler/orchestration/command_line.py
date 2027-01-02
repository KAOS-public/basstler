"""
The ``basstler orchestration`` commands.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from cyclopts import App, Parameter

from basstler.exit_codes import ExitCode
from basstler.git.commands import GitCommandRunner
from basstler.github.client import GitHubRestClient
from basstler.github.repository import Repository
from basstler.github.repository_option import RepositoryOption
from basstler.orchestration.command_names import OrchestrationCommand
from basstler.orchestration.delegation import (
    CloudSession,
    Delegation,
)
from basstler.orchestration.mode import OrchestrationMode
from basstler.orchestration.mode_setting import ModeSetter, OrchestrationModeStore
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
    help="Print the delegation an orchestrator session's children carry, and set its mode.",
)
"""
The ``orchestration`` command group.
"""


def named_or_current_repository(repository: Repository | None) -> Repository:
    """
    :param repository: The repository a command was given, ``None`` when none.
    :return: *repository*, else the one the current clone's ``origin`` names.
    """
    if repository is not None:
        return repository
    return Repository.from_configured_remote(
        git=GitCommandRunner(working_directory=Path.cwd())
    )


@Parameter(name="*")
@dataclass(frozen=True, kw_only=True)
class DelegationOptions:
    """
    What a delegation is printed with.
    """

    reserved_decision: tuple[str, ...] = ()
    """
    A decision the project reserves to the user beyond the built-in ones; repeatable.
    """

    mode: OrchestrationMode | None = None
    """
    The orchestration's mode, no looser than the repository's setting; the setting when
    not given.
    """

    repository: RepositoryOption = None
    """
    The repository the session works on, as owner/name; the current clone's when
    not given.
    """


@orchestration_app.command(name=OrchestrationCommand.DELEGATION)
def print_delegation(
    orchestrator_session: str,
    *,
    options: Annotated[DelegationOptions | None, Parameter()] = None,
) -> OrchestrationExitCode:
    """
    Print the delegation to append to the system prompt of a session the orchestrator
    starts.

    :param orchestrator_session: The orchestrator session's id.
    :param options: What to print it with; :class:`DelegationOptions`' defaults when
        none is given.
    :return: :attr:`OrchestrationExitCode.SUCCESS`; a failure raises instead.
    """
    options = options or DelegationOptions()
    orchestrator = CloudSession(identifier=orchestrator_session)
    mode_in_force = (
        options.mode
        if options.mode is OrchestrationMode.PRODUCTION
        else OrchestrationModeStore.from_project_root(
            project_root=Path.cwd()
        ).delegated_mode(
            repository=named_or_current_repository(options.repository),
            option=options.mode,
        )
    )
    logger.info(
        Delegation(
            orchestrator=orchestrator,
            project_reserved_decisions=options.reserved_decision,
            mode=mode_in_force,
        ).system_prompt_text
    )
    return OrchestrationExitCode.SUCCESS


@orchestration_app.command(name=OrchestrationCommand.SHOW_MODE)
def show_mode(repository: RepositoryOption = None) -> OrchestrationExitCode:
    """
    Print the orchestration mode the notes branch sets for a repository.

    :param repository: The repository, as ``owner/name``; the current clone's when not
        given.
    :return: :attr:`OrchestrationExitCode.SUCCESS`; a failure raises instead.
    """
    logger.info(
        OrchestrationModeStore.from_project_root(project_root=Path.cwd()).mode_in_force(
            repository=named_or_current_repository(repository)
        )
    )
    return OrchestrationExitCode.SUCCESS


@orchestration_app.command(name=OrchestrationCommand.SET_MODE)
def set_mode(
    mode: OrchestrationMode, repository: RepositoryOption = None
) -> OrchestrationExitCode:
    """
    Set a repository's orchestration mode, which applies where a command names none,
    and push the notes branch. Only the notes repository's owner or an admin of it may
    set a mode other than production, and not from a cloud session.

    .. warning:: The owner check identifies the GitHub account, not the person: a
        session outside the cloud that holds the owner's credential passes it.

    :param mode: The mode to set.
    :param repository: The repository, as ``owner/name``; the current clone's when not
        given.
    :return: :attr:`OrchestrationExitCode.SUCCESS`; a failure raises instead.
    """
    OrchestrationModeStore.from_project_root(project_root=Path.cwd()).write_mode(
        repository=named_or_current_repository(repository),
        mode=mode,
        setter=ModeSetter.from_session(
            project_root=Path.cwd(), client=GitHubRestClient()
        ),
    )
    return OrchestrationExitCode.SUCCESS
