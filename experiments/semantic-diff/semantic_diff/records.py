"""
What the program writes down about a pull request, and where.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Self

from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

from semantic_diff.explanation import Explanation
from semantic_diff.unexplained import NewDefinition


class RecordOfPullRequest(ValidatedJSONModel):
    """
    Anything recorded about one pull request, in a file of its own.
    """

    identifier: str
    """
    The pull request, as :attr:`sample.DrawnPullRequest.identifier` names it.
    """

    @staticmethod
    def path_in(directory: Path, identifier: str) -> Path:
        """
        :param directory: The directory of the records.
        :param identifier: A pull request.
        :return: The file of its record.
        """
        return directory / f"{identifier}.json"

    @classmethod
    def read_from(cls, directory: Path, identifier: str) -> Self:
        """
        :param directory: The directory of the records.
        :param identifier: A pull request.
        :return: Its record.
        """
        text = TextFile(cls.path_in(directory, identifier)).read()
        return cls.from_json(json.loads(text))

    @classmethod
    def all_in(cls, directory: Path) -> Iterator[Self]:
        """
        :param directory: The directory of the records.
        :return: Every record, ordered by file name.
        """
        for path in sorted(directory.glob("*.json")):
            yield cls.from_json(json.loads(TextFile(path).read()))

    def write_to(self, directory: Path) -> None:
        """
        :param directory: The directory of the records, created when missing.
        """
        directory.mkdir(parents=True, exist_ok=True)
        text = json.dumps(self.to_json(), indent=1, ensure_ascii=False)
        TextFile(self.path_in(directory, self.identifier)).write(text + "\n")


class ExplainedPullRequest(RecordOfPullRequest):
    """
    The actions found for one pull request, or why there are none.
    """

    seconds: float
    """
    How long finding them took, reading the files from git included.
    """

    explanation: dict[str, Any] | None = None
    """
    What :attr:`semantic_diff.explanation.Explanation.record` gave, ``None`` after a
    crash.
    """

    new_definitions: tuple[NewDefinition, ...] = ()
    """
    The functions and classes that come from none of the base, all to be read.
    """

    failure: str = ""
    """
    The end of what the crashed program printed.
    """

    @property
    def found(self) -> Explanation:
        """
        The actions; none after a crash.
        """
        if self.explanation is None:
            return Explanation(())
        return Explanation.from_record(self.explanation)
