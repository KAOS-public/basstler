"""
A program standing in for ``claude`` on the ``PATH``, which answers what a test wrote
down.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

import pytest

from basstler.text_file import TextFile

from basstler_testing.constants.environment import SearchPathVariable
from basstler_testing.executable_stubs import ExecutableStubDirectory

STAND_IN_FOLDER_VARIABLE = "STUB_CLAUDE_FOLDER"
"""
The environment variable ``dataset/stubs/claude.sh`` finds its folder by.
"""


class StandInFile(StrEnum):
    """
    The files ``dataset/stubs/claude.sh`` reads and writes in its folder.
    """

    ARGUMENTS = "arguments"
    DIRECTORY_LISTING = "directory-listing"
    QUESTION = "question.json"
    RUNS = "runs"
    REPLY = "reply.json"
    SLOW = "slow"
    REFUSAL = "refusal"


@dataclass(frozen=True, kw_only=True)
class ClaudeStandIn:
    """
    The stub with the folder it is steered by.
    """

    folder: Path
    """
    Where it keeps what it was asked and finds what to answer.
    """

    @classmethod
    def put_on_path(
        cls, *, parent: Path, monkeypatch: pytest.MonkeyPatch
    ) -> ClaudeStandIn:
        """
        :param parent: A directory of the test.
        :param monkeypatch: Undoes the change of the ``PATH`` afterwards.
        :return: The stand-in, found before any real ``claude``, answering nothing yet.
        """
        stubs = ExecutableStubDirectory.create(parent=parent)
        stubs.install(executable_name="claude")
        folder = parent / "claude-stand-in"
        folder.mkdir()
        monkeypatch.setenv(
            SearchPathVariable.EXECUTABLE_SEARCH_PATH, stubs.ahead_of_inherited_path()
        )
        monkeypatch.setenv(STAND_IN_FOLDER_VARIABLE, folder.as_posix())
        stand_in = cls(folder=folder)
        stand_in.answer(pieces=[])
        return stand_in

    @staticmethod
    def take_off_path(*, monkeypatch: pytest.MonkeyPatch) -> None:
        """
        Leave no ``claude`` on the ``PATH``, whatever the computer has.

        :param monkeypatch: Undoes the change afterwards.
        """
        variable = SearchPathVariable.EXECUTABLE_SEARCH_PATH
        directories = os.environ.get(variable, os.defpath).split(os.pathsep)
        monkeypatch.setenv(
            variable,
            os.pathsep.join(
                directory
                for directory in directories
                if not any(Path(directory).glob("claude*"))
            ),
        )

    def _write(self, *, name: StandInFile, text: str) -> None:
        """
        :param name: A file of the folder.
        :param text: What it holds from now on.
        """
        TextFile(path=self.folder / name).write(text=text)

    def answer(self, *, pieces: Iterable[Any]) -> None:
        """
        :param pieces: What it says of each piece it is asked about, in the form
            ``claude --print --output-format json`` returns structured output.
        """
        reply = {
            "type": "result",
            "subtype": "success",
            "is_error": False,
            "result": "Done.",
            "structured_output": {"pieces": list(pieces)},
        }
        self._write(name=StandInFile.REPLY, text=json.dumps(reply))

    def say(self, *, text: str) -> None:
        """
        :param text: What it prints instead of an answer.
        """
        self._write(name=StandInFile.REPLY, text=text)

    def refuse(self, *, saying: str) -> None:
        """
        :param saying: What it says when it ends with an error.
        """
        self._write(name=StandInFile.REFUSAL, text=saying)

    def take_long(self) -> None:
        """
        Let it answer nothing for a minute.
        """
        self._write(name=StandInFile.SLOW, text="")

    @property
    def run_count(self) -> int:
        """
        How often it was started.
        """
        runs = self.folder / StandInFile.RUNS
        return len(TextFile(path=runs).read().splitlines()) if runs.exists() else 0

    @property
    def arguments(self) -> list[str]:
        """
        What its last run was started with.
        """
        text = TextFile(path=self.folder / StandInFile.ARGUMENTS).read()
        return text.split("\0")[:-1]

    @property
    def directory_listing(self) -> str:
        """
        The names of the files where its last run was started.
        """
        return TextFile(path=self.folder / StandInFile.DIRECTORY_LISTING).read()

    @property
    def question(self) -> dict[str, Any]:
        """
        What it was asked last.
        """
        return json.loads(TextFile(path=self.folder / StandInFile.QUESTION).read())

    @property
    def names_asked_about(self) -> list[str]:
        """
        The name of each piece it was asked about last, in order.
        """
        return [piece["work"] for piece in self.question["pieces"]]
