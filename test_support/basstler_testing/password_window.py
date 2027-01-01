"""
A window asking for a password, which git would open.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Self

import pytest

from basstler.git.environment import GitVariable
from basstler.text_file import TextFile


@dataclass(frozen=True, kw_only=True)
class PasswordWindow:
    """
    A program that leaves a file behind instead of showing a window.
    """

    trace: Path
    """
    The file, there once it was opened.
    """

    @classmethod
    def put_in_place(cls, *, folder: Path, monkeypatch: pytest.MonkeyPatch) -> Self:
        """
        Have git ask there, and in the terminal too, whatever this computer is set to.

        :param folder: An existing folder.
        :param monkeypatch: What undoes it.
        :return: The window, not opened yet.
        """
        window = cls(trace=folder / "asked")
        program = folder / "window"
        TextFile(path=program).write(
            text=f"#!/bin/sh\ntouch '{window.trace.as_posix()}'\necho baker\n"
        )
        program.chmod(0o755)
        monkeypatch.setenv(GitVariable.ASKPASS, program.as_posix())
        monkeypatch.setenv(GitVariable.TERMINAL_PROMPT, "1")
        return window

    @property
    def was_opened(self) -> bool:
        """
        Whether somebody was asked.
        """
        return self.trace.exists()
