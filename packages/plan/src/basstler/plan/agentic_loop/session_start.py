"""
Starting the session an agentic loop runs next: in the cloud by the finished session
itself, on a computer as a Claude Code process of its own.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum

from basstler.class_property import classproperty
from basstler.git.commands import GitCommandRunner
from basstler.git.environment import GitBasstlerVariable
from basstler.locations import ClaudeCodeVariable
from basstler.plan.agentic_loop.exceptions import ClaudeCodeMissingError
from basstler.plan.agentic_loop.stage import NextSession
from basstler.plan.locations import AgenticLoopLocation, PlanStateLocation
from basstler.playbook.turn_end import ContinuedTurn
from basstler.render_common import TemplatePage
from basstler.session_tool import CloudSessionTool

# %% starting a session


class SessionStarter(ABC):
    """
    Starts the session an agentic loop runs next, when a turn ends.
    """

    @abstractmethod
    def start(self, *, session: NextSession) -> ContinuedTurn | None:
        """
        :param session: The session to start.
        :return: What the finished session still has to do to start it, ``None`` once it
            is started.
        """

    @staticmethod
    def for_this_machine(*, git: GitCommandRunner) -> SessionStarter:
        """
        :param git: The checkout the finished session ran in.
        :return: The starter for a cloud session when this one is, else the one for a
            process on this computer.
        """
        if ClaudeCodeVariable.REMOTE.is_true():
            return CloudSessionStarter()
        return LocalSessionStarter(git=git)


# %% in the cloud


@dataclass(frozen=True, kw_only=True)
class CloudSessionRequest(TemplatePage):
    """
    What a cloud session is told to do to start the loop's next session.
    """

    session: NextSession
    """
    The session to start.
    """

    @classproperty
    def template(cls) -> str:
        return AgenticLoopLocation.CLOUD_REQUEST_TEMPLATE.name

    def render(self) -> str:
        """
        :return: The instruction, in Markdown.
        """
        return self.render_template(
            session=self.session, create_session_tool=CloudSessionTool.CREATE_SESSION
        )


class CloudSessionStarter(SessionStarter):
    """
    Keeps the finished cloud session's turn going, to start the next session itself: a
    hook cannot call the cloud's session tools.
    """

    def start(self, *, session: NextSession) -> ContinuedTurn:
        return ContinuedTurn(reason=CloudSessionRequest(session=session).render())


# %% on this computer


class ClaudeCodeCommand(StrEnum):
    """
    The parts of the Claude Code command line a local session is started with.
    """

    EXECUTABLE = "claude"
    """
    The command itself.
    """

    PRINT = "--print"
    """
    Runs one prompt to its end without an interactive terminal.
    """


@dataclass(frozen=True, kw_only=True)
class LocalSessionStarter(SessionStarter):
    """
    Starts the next session as a Claude Code process in the finished session's checkout,
    which outlives the hook, is not waited for as the hook is, and appends what it prints
    to :attr:`PlanStateLocation.AGENTIC_LOOP_LOG`.
    """

    git: GitCommandRunner
    """
    The checkout the session runs in.
    """

    def start(self, *, session: NextSession) -> None:
        """
        :raises ClaudeCodeMissingError: If no Claude Code command is on the search path.
        """
        executable = shutil.which(ClaudeCodeCommand.EXECUTABLE)
        if executable is None:
            raise ClaudeCodeMissingError(executable=ClaudeCodeCommand.EXECUTABLE)
        log = self.git.repository_state_path(
            location=PlanStateLocation.AGENTIC_LOOP_LOG
        )
        log.parent.mkdir(parents=True, exist_ok=True)
        environment = {
            name: value
            for name, value in os.environ.items()
            if name != GitBasstlerVariable.SESSION_WAITS
        }
        with log.open("a", encoding="utf-8") as output:
            subprocess.Popen(
                [executable, ClaudeCodeCommand.PRINT, session.prompt],
                cwd=self.git.working_directory,
                env=environment,
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
