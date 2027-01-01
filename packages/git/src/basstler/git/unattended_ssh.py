"""
Having git connect over ssh where nobody is there to answer a question.
"""

from __future__ import annotations

import shlex
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import PurePosixPath

from basstler.git.environment import GitVariable


@dataclass(frozen=True, kw_only=True)
class UnattendedSSH:
    """
    The user's own way to connect over ssh, told to fail instead of asking.
    """

    configured_command: str
    """
    What ``core.sshCommand`` holds, empty when it is not set.
    """

    option: str = "-o BatchMode=yes"
    """
    What tells OpenSSH to ask nothing.
    """

    def variables(self, *, environment: Mapping[str, str]) -> dict[str, str]:
        """
        :param environment: The environment git is started in.
        :return: What to add to it, nothing where another program than OpenSSH connects,
            which does not know :attr:`option`.
        """
        command = environment.get(GitVariable.SSH_COMMAND) or self.configured_command
        if not command and environment.get(GitVariable.SSH_PROGRAM):
            return {}
        command = command or "ssh"
        if PurePosixPath(shlex.split(command)[0]).stem != "ssh":
            return {}
        return {GitVariable.SSH_COMMAND: f"{command} {self.option}"}
