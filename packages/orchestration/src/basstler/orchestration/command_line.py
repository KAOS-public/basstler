"""
The ``basstler orchestration`` commands.
"""

from __future__ import annotations

from pathlib import Path

from cyclopts import App

from basstler.exit_codes import ExitCode
from basstler.git.commands import GitCommandRunner
from basstler.orchestration.command_names import OrchestrationCommand
from basstler.orchestration.delegation import (
    CloudSession,
    Delegation,
    OrchestrationMode,
)
from basstler.orchestration.question_sorting import (
    Question,
    QuestionRecord,
    StartedWork,
    UserOnlySubject,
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
    help="Print the delegation an orchestrator session's children carry, and sort the "
    "questions sessions would ask.",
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


@orchestration_app.command(name=OrchestrationCommand.DECIDE_AHEAD)
def print_question_record(
    question: str,
    *,
    recommended: str | None = None,
    other: tuple[str, ...] = (),
    subject: tuple[UserOnlySubject, ...] = (),
    only_the_user_knows: bool = False,
    cannot_be_undone: bool = False,
    leaves_work_for_later: bool = False,
    users_see_difference: bool = False,
    started_from: str = "HEAD",
) -> OrchestrationExitCode:
    """
    Say whether a question waits for the user or the work goes ahead of the answer, and
    print the lines to give the user.

    :param question: The question as the user would read it.
    :param recommended: The option you would take; leave it out when you have none.
    :param other: An option you would not take; repeatable.
    :param subject: A subject of the choice that is the user's alone; repeatable.
    :param only_the_user_knows: It asks what the user meant, wants or does.
    :param cannot_be_undone: The recommended option cannot be taken back.
    :param leaves_work_for_later: The recommended option leaves the work to another
        pull request.
    :param users_see_difference: The options differ in something users meet.
    :param started_from: The commit the branch was at when the work went ahead.
    :return: :attr:`OrchestrationExitCode.SUCCESS`; a failure raises instead.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    logger.info(
        QuestionRecord(
            question=Question(
                text=question,
                recommended_option=recommended,
                other_options=other,
                subjects=subject,
                only_the_user_knows=only_the_user_knows,
                cannot_be_undone=cannot_be_undone,
                leaves_work_for_later=leaves_work_for_later,
                users_see_difference=users_see_difference,
            ),
            started_work=StartedWork(
                git=git, start_commit=git.commit_at(reference=started_from)
            ),
        ).text
    )
    return OrchestrationExitCode.SUCCESS
