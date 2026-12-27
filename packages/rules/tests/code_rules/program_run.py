"""
What a program does when it is run, to compare it with the same program fixed.
"""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from basstler.directory_tree import DirectoryTree
from basstler.text_file import UTF_8, TextFile


@dataclass(frozen=True, kw_only=True)
class ProgramRun:
    """
    One run of a program in an empty directory.
    """

    output: str
    """
    What the program printed.
    """

    error: str | None
    """
    The class of the error that ended it; none where it ran to its end.
    """

    @classmethod
    def from_source(cls, *, source: str, directory: Path) -> ProgramRun:
        """
        :param source: The program's source text.
        :param directory: The directory whose subdirectory the program runs in, which is
            the same one for every run.
        :return: What the program did, its text read and written as UTF-8.
        """
        working_directory = directory / "run"
        working_directory.mkdir()
        program = TextFile(path=directory / "program.py")
        program.write(text=source)
        completed = subprocess.run(
            [sys.executable, "-X", "utf8", program.path],
            cwd=working_directory,
            capture_output=True,
            encoding=UTF_8,
        )
        DirectoryTree(root=working_directory).remove()
        error = None
        if completed.returncode:
            error = completed.stderr.splitlines()[-1].partition(":")[0]
        return cls(output=completed.stdout, error=error)
