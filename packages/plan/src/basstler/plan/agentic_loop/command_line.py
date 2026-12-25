"""
The ``basstler agentic-loop`` commands: turning the loop on or off, and recording a
finished stage so the end of its turn starts the next one.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Annotated

from cyclopts import App, Parameter
from pydantic import PositiveInt

from basstler.exit_codes import ExitCode
from basstler.git.commands import GitCommandRunner
from basstler.plan.agentic_loop.settings import LoopSettingsStore
from basstler.plan.agentic_loop.stage import (
    AgenticLoop,
    ChangesCompletion,
    LoopPullRequest,
    LoopStep,
    PendingSessions,
    ReviewCompletion,
    StageCompletion,
)
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""


class AgenticLoopExitCode(ExitCode):
    """
    What a ``basstler agentic-loop`` command's exit status tells its caller.
    """

    SUCCESS = 0
    """
    The command did what it was asked.
    """


agentic_loop_app = App(
    name="agentic-loop",
    help="Turn the agentic loop on or off, and record the stages it finishes.",
)
"""
The ``agentic-loop`` command group.
"""

LoopRequest = Annotated[bool | None, Parameter(name="--loop", negative="--no-loop")]
"""
Whether this run asks for the loop on or off, overriding the user's setting.
"""

# %% the setting


@agentic_loop_app.command(name="show")
def show_settings() -> AgenticLoopExitCode:
    """
    Print the user's loop setting as JSON.
    """
    settings = LoopSettingsStore.from_project_root(project_root=Path.cwd()).read()
    logger.info(json.dumps(settings.to_json()))
    return AgenticLoopExitCode.SUCCESS


@agentic_loop_app.command(name="turn-on")
def turn_on(*, rounds: PositiveInt | None = None) -> AgenticLoopExitCode:
    """
    Turn the loop on, and push the notes branch.

    :param rounds: The most reviews one pull request gets; unchanged when not given.
    """
    store = LoopSettingsStore.from_project_root(project_root=Path.cwd())
    settings = store.read()
    store.write(
        document=dataclasses.replace(
            settings,
            enabled=True,
            maximum_review_rounds=(
                settings.maximum_review_rounds if rounds is None else rounds
            ),
        ),
        message="Turn the agentic loop on",
    )
    return show_settings()


@agentic_loop_app.command(name="turn-off")
def turn_off() -> AgenticLoopExitCode:
    """
    Turn the loop off, and push the notes branch.
    """
    store = LoopSettingsStore.from_project_root(project_root=Path.cwd())
    store.write(
        document=dataclasses.replace(store.read(), enabled=False),
        message="Turn the agentic loop off",
    )
    return show_settings()


# %% finished stages


def record_successor(*, completion: StageCompletion, requested: bool | None) -> None:
    """
    Record the session the loop starts after *completion*, and print what it does.

    :param completion: The stage that finished.
    :param requested: Whether the run asked for the loop on or off.
    """
    project_root = Path.cwd()
    loop = AgenticLoop(
        settings=LoopSettingsStore.from_project_root(project_root=project_root).read(),
        requested=requested,
    )
    step = LoopStep.from_successor(successor=loop.successor(completion=completion))
    if step.next_session is not None:
        git = GitCommandRunner(working_directory=project_root)
        PendingSessions(git=git).record(session=step.next_session)
    logger.info(json.dumps(step.to_json()))


@agentic_loop_app.command(name="finish-changes")
def finish_changes(
    *, pull_request_number: int, review_round: int, loop: LoopRequest = None
) -> AgenticLoopExitCode:
    """
    Record that a kickoff or resolve pushed its changes, so the next review starts when
    the turn ends.

    :param pull_request_number: The pull request of the checked-out branch.
    :param review_round: The review the resolve addressed; ``0`` for a kickoff.
    :param loop: Turn the loop on or off for this run.
    """
    pull_request = LoopPullRequest.checked_out(
        git=GitCommandRunner(working_directory=Path.cwd()), number=pull_request_number
    )
    record_successor(
        completion=ChangesCompletion(
            pull_request=pull_request, review_round=review_round
        ),
        requested=loop,
    )
    return AgenticLoopExitCode.SUCCESS


@agentic_loop_app.command(name="finish-review")
def finish_review(
    *,
    pull_request_number: int,
    review_round: int,
    findings: int,
    loop: LoopRequest = None,
) -> AgenticLoopExitCode:
    """
    Record that a review posted its findings, so their resolve starts when the turn
    ends.

    :param pull_request_number: The pull request of the checked-out branch.
    :param review_round: The review that finished, counting from 1.
    :param findings: How many findings are unresolved, those of earlier reviews
        included.
    :param loop: Turn the loop on or off for this run.
    """
    pull_request = LoopPullRequest.checked_out(
        git=GitCommandRunner(working_directory=Path.cwd()), number=pull_request_number
    )
    record_successor(
        completion=ReviewCompletion(
            pull_request=pull_request, review_round=review_round, findings=findings
        ),
        requested=loop,
    )
    return AgenticLoopExitCode.SUCCESS
