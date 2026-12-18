"""
Where basstler keeps what it remembers about one Claude Code session.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from basstler.environment import UserDirectoryVariable
from basstler.locations import SessionStateLocation


@dataclass(frozen=True)
class SessionState:
    """
    The files basstler keeps for one session.
    """

    session_id: UUID
    """
    The session's identifier, as Claude Code gives it to hooks.
    """

    sessions_directory: Path
    """
    The directory holding every session's state.
    """

    @staticmethod
    def user_sessions_directory() -> Path:
        """
        :return: The directory of every session's state in the user's cache directory,
            as the environment names it.
        """
        cache = UserDirectoryVariable.CACHE_HOME.directory(os.environ)
        return cache / SessionStateLocation.SESSIONS

    def path_of(self, location: SessionStateLocation) -> Path:
        """
        :param location: A file kept for each session.
        :return: Where this session's copy is, whether or not it exists.
        """
        return self.sessions_directory / str(self.session_id) / location
