"""
What a session's start leaves to show the plugin's hooks are live in it: a stamp of the
installed version and the hook registrations in force, kept for that session.

Usage:
    "${BASSTLER_PYTHON}" -m basstler.playbook.hook_stamp < <hook input>
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from uuid import UUID

from cyclopts import App

from basstler.exit_codes import StackExitCode
from basstler.json_model import ValidatedJSONModel
from basstler.locations import SessionStateLocation
from basstler.package_map import Distribution
from basstler.playbook.plugin import HookRegistrations, HookRegistrationsFile
from basstler.playbook.session_state import SessionState
from basstler.playbook.step_failure import HookWarning, StepFailure, UndoneWork
from basstler.plugin_root import PluginRoot
from basstler.text_file import TextFile

# %% what Claude Code sends


class StartingSession(ValidatedJSONModel):
    """
    The input Claude Code gives a ``SessionStart`` hook.
    """

    session_id: UUID
    """
    The session starting or resuming.
    """


# %% the stamp


class HookStamp(ValidatedJSONModel):
    """
    What a session's start found in force.
    """

    session_id: UUID
    """
    The session the stamp is for.
    """

    basstler_version: str
    """
    The version of basstler installed for the plugin.
    """

    registrations: HookRegistrations
    """
    The plugin's hook registrations, as Claude Code loaded them for the session.
    """

    written_at: datetime
    """
    When the session's start wrote the stamp.
    """

    @classmethod
    def of_plugin(cls, session_id: UUID, environment: Mapping[str, str]) -> HookStamp:
        """
        :param session_id: The session starting.
        :param environment: The environment the hook runs in, which exports the plugin.
        :return: The stamp of the plugin that environment exports, written now.
        :raises basstler.exceptions.PluginRootUnsetError: If no plugin root is exported.
        """
        registrations = HookRegistrationsFile.read_registrations(
            PluginRoot.locate(environment)
        )
        return cls(
            session_id, version(Distribution.CORE), registrations, datetime.now(UTC)
        )


@dataclass(frozen=True)
class HookStampFile:
    """
    The file holding one session's stamp.
    """

    session: SessionState
    """
    The session the stamp is for.
    """

    @property
    def path(self) -> Path:
        """
        Where the stamp is, whether or not it exists.
        """
        return self.session.path_of(SessionStateLocation.HOOK_STAMP)

    def write(self, stamp: HookStamp) -> None:
        """
        Replace the session's stamp by *stamp*.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        TextFile(self.path).write(json.dumps(stamp.to_json()))

    def read(self) -> HookStamp | None:
        """
        :return: The session's stamp, ``None`` when its start left none.
        """
        if not self.path.is_file():
            return None
        return HookStamp.from_json(json.loads(TextFile(self.path).read()))

    @classmethod
    def stamp_hook_input(
        cls, hook_input: str, environment: Mapping[str, str]
    ) -> HookWarning | None:
        """
        :param hook_input: What Claude Code wrote on the hook's standard input.
        :param environment: The environment the hook runs in.
        :return: The warning that nothing was stamped, ``None`` once the stamp is
            written.
        """
        written = StepFailure.caught(
            "stamping the hooks", cls.write_stamp, hook_input, environment
        )
        if isinstance(written, StepFailure):
            return HookWarning.for_failures(UndoneWork.NOT_STAMPED, (written,))
        return None

    @classmethod
    def write_stamp(cls, hook_input: str, environment: Mapping[str, str]) -> None:
        """
        Write the stamp of the session *hook_input* starts, in the user's cache the
        environment names.
        """
        session_id = StartingSession.from_json(json.loads(hook_input)).session_id
        sessions_directory = SessionState.user_sessions_directory(environment)
        cls(SessionState(session_id, sessions_directory)).write(
            HookStamp.of_plugin(session_id, environment)
        )


# %% the command line

app = App(help=__doc__)
"""
The command, which reads the hook input from standard input.
"""


@app.default
def stamp_hooks() -> StackExitCode:
    """
    Write the starting session's stamp, and print the warning that nothing was stamped
    when it cannot be written.

    :return: :attr:`StackExitCode.SUCCESS`, also when nothing was stamped, so the
        session starts either way.
    """
    warning = HookStampFile.stamp_hook_input(sys.stdin.read(), os.environ)
    if warning is not None:
        sys.stdout.write(json.dumps(warning.to_json()))
    return StackExitCode.SUCCESS


if __name__ == "__main__":
    app()
