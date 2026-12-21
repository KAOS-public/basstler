"""
The ``basstler hooks`` commands: checking that the plugin's hooks are live in the session
running them, from the stamp its start left, and counting what its gates did.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from importlib.metadata import version
from uuid import UUID

from cyclopts import App

from basstler.exit_codes import ExitCode
from basstler.locations import ClaudeCodeVariable
from basstler.package_map import Distribution
from basstler.playbook.commands import HooksCommand
from basstler.playbook.gate_events import GateEventLog
from basstler.playbook.hook_event import HookEvent
from basstler.playbook.hook_stamp import HookStamp, HookStampFile
from basstler.playbook.plugin import HookRegistrations, PackageModuleCommand
from basstler.playbook.session_state import SessionState
from basstler.playbook.step_failure import StepFailure
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(__name__)
"""
This module's logger, which is also what its commands print through.
"""

REQUIREMENT_SEPARATOR = ":"
"""
What separates the event from the module in a requirement given on the command line.
"""

# %% what the check tells its caller


class HooksExitCode(ExitCode):
    """
    What a ``basstler hooks`` command's exit status tells its caller.
    """

    SUCCESS = 0
    """
    The hooks are live in the session, every one named among them.
    """

    USAGE = 2
    """
    A requirement names no event a plugin hook runs on.
    """

    NOT_IN_SESSION = 3
    """
    The command runs in no Claude Code session it can name: the session's identifier
    is unset, or not of a session identifier's shape.
    """

    STAMP_MISSING = 4
    """
    The session's start left no stamp: the plugin's hooks did not run for it.
    """

    STAMP_STALE = 5
    """
    The stamp found is of another session, or of a basstler version since replaced.
    """

    REGISTRATION_MISSING = 6
    """
    A registration the caller named is not among those in force.
    """

    STAMP_UNREADABLE = 7
    """
    The session's stamp exists but cannot be read as a stamp.
    """


# %% a registration the caller relies on


@dataclass(frozen=True)
class HookRequirement:
    """
    A hook a caller relies on: a module of the package run on one event.
    """

    event: HookEvent
    """
    The event the hook runs on.
    """

    module_name: str
    """
    The module the hook runs, below the package, as the entry point takes it.
    """

    @classmethod
    def from_text(cls, text: str) -> HookRequirement | None:
        """
        :param text: The event and the module, joined by :data:`REQUIREMENT_SEPARATOR`.
        :return: The requirement, ``None`` when *text* names no event.
        """
        event, _, module_name = text.partition(REQUIREMENT_SEPARATOR)
        if event not in tuple(HookEvent) or not module_name:
            return None
        return cls(HookEvent(event), module_name)

    def is_met_by(self, registrations: HookRegistrations) -> bool:
        """
        :return: Whether *registrations* run the module on the event.
        """
        command_line = PackageModuleCommand.command_line_of_module(self.module_name)
        return any(
            handler.command == command_line
            for group in registrations.hooks.get(self.event, ())
            for handler in group.hooks
        )


# %% the check


@dataclass(frozen=True)
class HooksVerdict:
    """
    What the check found, as its exit status and the sentence explaining it.
    """

    exit_code: HooksExitCode
    """
    The status the command exits with.
    """

    explanation: str
    """
    What was found, and what to do when it is not success.
    """


@dataclass(frozen=True)
class LiveHooksCheck:
    """
    The check of one session's stamp against what its caller relies on.
    """

    session: SessionState
    """
    The session asked about.
    """

    installed_version: str
    """
    The basstler version installed now.
    """

    def verdict(self, requirements: tuple[HookRequirement, ...]) -> HooksVerdict:
        """
        :param requirements: The registrations the caller relies on.
        :return: Success only when the session's stamp can be read, is of this session
            and version, and holds every requirement.
        """
        stamp_file = HookStampFile(self.session)
        stamp = StepFailure.caught("reading the hook stamp", stamp_file.read)
        if isinstance(stamp, StepFailure):
            return HooksVerdict(
                HooksExitCode.STAMP_UNREADABLE,
                f"The hook stamp {stamp_file.path} cannot be read ({stamp.cause}). "
                "Resume or restart the session so its start writes it again.",
            )
        if stamp is None:
            return HooksVerdict(
                HooksExitCode.STAMP_MISSING,
                "No hook stamp for this session: the basstler plugin's hooks did not "
                "run when it started. Start the session with the plugin enabled.",
            )
        if self.is_stale(stamp):
            return HooksVerdict(
                HooksExitCode.STAMP_STALE,
                f"The hook stamp is of session {stamp.session_id} and basstler "
                f"{stamp.basstler_version}, not of this session and basstler "
                f"{self.installed_version}. Resume or restart the session so its start "
                "stamps the hooks in force.",
            )
        missing = [
            requirement
            for requirement in requirements
            if not requirement.is_met_by(stamp.registrations)
        ]
        if missing:
            named = ", ".join(
                f"{requirement.event}{REQUIREMENT_SEPARATOR}{requirement.module_name}"
                for requirement in missing
            )
            return HooksVerdict(
                HooksExitCode.REGISTRATION_MISSING,
                f"Not registered in this session: {named}. The plugin loaded does not "
                "run them; update it, or do not rely on them.",
            )
        return HooksVerdict(
            HooksExitCode.SUCCESS,
            f"The basstler {stamp.basstler_version} hooks are live in this session, "
            f"stamped at {stamp.written_at.isoformat()}.",
        )

    def is_stale(self, stamp: HookStamp) -> bool:
        """
        :return: Whether *stamp* is of another session or another basstler version.
        """
        return (
            stamp.session_id != self.session.session_id
            or stamp.basstler_version != self.installed_version
        )


# %% the command line

hooks_app = App(
    name=HooksCommand.group,
    help="Check that the basstler plugin's hooks are live, and count what they refused.",
)
"""
The ``hooks`` command group.
"""


@hooks_app.command(name=HooksCommand.CHECK)
def check(*requirements: str) -> HooksExitCode:
    """
    Exit successfully only when this session's start stamped the plugin's hooks, with
    the installed version, and every hook named is among them.

    :param requirements: Hooks the caller relies on, each as an event and a module
        joined by a colon, such as ``PreToolUse:playbook.tool_call``.
    """
    session_identifier = os.environ.get(ClaudeCodeVariable.SESSION_IDENTIFIER)
    if not session_identifier:
        logger.error(
            f"Not in a Claude Code session: {ClaudeCodeVariable.SESSION_IDENTIFIER} "
            "is not set, so no session's hooks can be checked."
        )
        return HooksExitCode.NOT_IN_SESSION
    parsed = tuple(HookRequirement.from_text(text) for text in requirements)
    if None in parsed:
        logger.error(
            "Each requirement is an event and a module joined by "
            f"{REQUIREMENT_SEPARATOR!r}, the event one of: {', '.join(HookEvent)}."
        )
        return HooksExitCode.USAGE
    session_id = StepFailure.caught(
        "reading the session identifier", UUID, session_identifier
    )
    if isinstance(session_id, StepFailure):
        logger.error(
            f"Not in a Claude Code session: {ClaudeCodeVariable.SESSION_IDENTIFIER} is "
            f"{session_identifier!r}, which is no session identifier."
        )
        return HooksExitCode.NOT_IN_SESSION
    session = SessionState(session_id, SessionState.user_sessions_directory())
    verdict = LiveHooksCheck(session, version(Distribution.CORE)).verdict(parsed)
    if verdict.exit_code is HooksExitCode.SUCCESS:
        logger.info(verdict.explanation)
    else:
        logger.error(verdict.explanation)
    return verdict.exit_code


@hooks_app.command(name=HooksCommand.GATE_COUNTS)
def gate_counts() -> HooksExitCode:
    """
    Print how often each gate refused a tool call or broke, over every session this
    machine still keeps the state of.
    """
    counts = GateEventLog.counts_in(SessionState.user_sessions_directory())
    for count in counts:
        logger.info(count.description)
    if not counts:
        logger.info("No gate refused a tool call or broke on this machine.")
    return HooksExitCode.SUCCESS
