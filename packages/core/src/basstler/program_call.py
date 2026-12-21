"""
A program started with arguments, and the mixin of what holds one.
"""

from __future__ import annotations

import argparse
import subprocess
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ProgramCall:
    """
    A program and the arguments it is started with.
    """

    program: str
    """
    The program's path, or the name it is found under on ``PATH``.
    """

    arguments: tuple[str, ...] = ()
    """
    What the program is started with, one word each.
    """

    @classmethod
    def from_words(cls, words: Iterable[str]) -> ProgramCall:
        """
        :param words: The program, then each of its arguments.
        :return: The call those words make.
        """
        program, *arguments = words
        return cls(program, tuple(arguments))

    @classmethod
    def from_command_line(
        cls, arguments: Sequence[str], description: str
    ) -> ProgramCall:
        """
        :param arguments: A command line's arguments: the program to run, then its own
            arguments.
        :param description: What the command line does, as ``--help`` says it.
        :return: The call those arguments name.
        """
        parser = argparse.ArgumentParser(description=description)
        parser.add_argument(
            "words",
            nargs=argparse.REMAINDER,
            help="the program to run, then its arguments",
        )
        return cls.from_words(parser.parse_args(arguments).words)

    @property
    def words(self) -> tuple[str, ...]:
        """
        The program, then each of its arguments.
        """
        return (self.program, *self.arguments)

    def run(
        self, input_text: str | None = None, working_directory: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        """
        :param input_text: What the program reads on its standard input, this process's
            own input when ``None``.
        :param working_directory: Where it runs, this process's directory when ``None``.
        :return: How the program answered, its output read as UTF-8.
        """
        return subprocess.run(
            self.words,
            input=input_text,
            cwd=working_directory,
            capture_output=True,
            encoding="utf-8",
        )


@dataclass(frozen=True)
class HasCommand:
    """
    Something that runs one command.
    """

    command: ProgramCall
    """
    The command it runs.
    """
