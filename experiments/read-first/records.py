"""What the experiment stores about pull requests and reads back."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Self

from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile


class StoredRecord(ValidatedJSONModel):
    """A record kept as one line of a file of JSON lines."""

    @classmethod
    def read_all(cls, path: Path) -> list[Self]:
        """:return: The records of a file."""
        return [
            cls.from_json(data=json.loads(line))
            for line in TextFile(path=path).read().splitlines()
        ]

    @staticmethod
    def write_all(records: list[StoredRecord], *, path: Path) -> None:
        """Store records in the order given."""
        text = "".join(f"{json.dumps(asdict(record))}\n" for record in records)
        TextFile(path=path).write(text=text)


class ChangedFunction(ValidatedJSONModel):
    """A function a pull request adds or alters, with the facts known at its merge."""

    path: str
    """Its file after the merge."""
    qualified_name: str
    """Its name with its classes."""
    line_count: int
    """The lines it has."""
    changed_lines: int
    """The lines the change adds in it and takes away from it."""
    complexity: int
    """Its cyclomatic complexity."""
    is_new: bool
    """Whether the file did not have it before."""
    is_reached: bool
    """Whether a test of the pull request names it or reaches it by name."""
    file_repairs: int
    """How many earlier candidates changed its file."""


class PullRequest(StoredRecord):
    """A merged pull request."""

    number: int
    """Its number."""
    merge: str
    """The commit that merged it."""
    order: int
    """Its place in the order of merging, from 0."""
    is_candidate: bool
    """Whether its words say that it repairs something."""
    functions: tuple[ChangedFunction, ...]
    """Its ranked functions in the order of the diff."""

    def position(self, *, path: str, qualified_name: str) -> int | None:
        """
        :param path: The file the function had in the commit that wrote it.
        :return: The place of a function among the ranked ones, if it is one of them.
        """
        own_name = qualified_name.split(".")[-1]
        places = range(len(self.functions))
        exact = [
            it
            for it in places
            if (self.functions[it].path, self.functions[it].qualified_name)
            == (path, qualified_name)
        ]
        moved = [
            it for it in places if self.functions[it].qualified_name == qualified_name
        ]
        renamed = [
            it
            for it in places
            if self.functions[it].qualified_name.split(".")[-1] == own_name
        ]
        return next((it[0] for it in (exact, moved, renamed) if len(it) == 1), None)


class Case(StoredRecord):
    """Lines one pull request wrote in a function and a later candidate took away."""

    number: int
    """The number the readers know it by."""
    repair: int
    """The order of the candidate."""
    writer: int
    """The order of the pull request that wrote the lines."""
    position: int
    """The function's place among the writer's ranked functions."""
    path: str
    """The function's file before the candidate."""
    qualified_name: str
    """Its name before the candidate."""
    lines: tuple[int, ...]
    """The lines taken away, by their number before the candidate."""


class Verdict(StoredRecord):
    """What one reader says about a case."""

    case: int
    """The number of the case."""
    verdict: str
    """``wrong``, ``wish`` or ``unclear``."""
    reason: str
    """Why, in a sentence."""


class RepairedFunction(StoredRecord):
    """A ranked function that was wrong when it was written."""

    writer: int
    """The order of the pull request that wrote it."""
    position: int
    """Its place among the ranked functions."""
    first_repair: int
    """The order of the first pull request that repaired it."""
