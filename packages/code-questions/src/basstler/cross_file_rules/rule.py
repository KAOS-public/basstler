"""
What a rule over a whole repository is, and what it reports.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath

from basstler.class_property import classproperty
from basstler.code_catalogue.definitions import AnyDefinition
from basstler.code_catalogue.python_source import LineSpan
from basstler.cross_file_rules.repository_code import RepositoryCode


@dataclass(frozen=True)
class HitPlace:
    """
    One place of the code a hit is about.
    """

    file: PurePosixPath
    """
    The file.
    """

    lines: LineSpan
    """
    The lines in it.
    """

    name: str
    """
    The qualified name of the definition there, or holding it.
    """

    @classmethod
    def from_definition(cls, definition: AnyDefinition) -> HitPlace:
        """
        :param definition: A definition.
        :return: Its place.
        """
        return cls(definition.file, definition.lines, definition.qualified_name)


@dataclass(frozen=True)
class Hit:
    """
    One thing a rule reports.
    """

    subject: str
    """
    What it is about, as the code spells it.
    """

    explanation: str
    """
    What is wrong, in one sentence.
    """

    places: tuple[HitPlace, ...]
    """
    Every place it is about, in the order of file and line.
    """

    @property
    def order(self) -> tuple[str, int, str]:
        """
        What the hits of a rule are listed by: the first place, then the subject.
        """
        first = self.places[0]
        return first.file.as_posix(), first.lines.first, self.subject


class CrossFileRule[Record, Found](ABC):
    """
    A rule decided from records of a whole repository.

    ``Record`` is what it reads of the repository, ``Found`` what it finds among them.
    """

    @classproperty
    @abstractmethod
    def name(cls) -> str:
        """
        The rule's name on the command line.
        """

    @classproperty
    @abstractmethod
    def statement(cls) -> str:
        """
        The rule, as a reader of the code is told it.
        """

    @abstractmethod
    def records(self, code: RepositoryCode) -> list[Record]:
        """
        :param code: A repository.
        :return: What the rule reads of it.
        """

    @abstractmethod
    def found_in_python(self, records: Sequence[Record]) -> list[Found]:
        """
        :param records: What the rule reads.
        :return: What breaks the rule, decided by ordinary Python.
        """

    @abstractmethod
    def found_by_query(self, records: Sequence[Record]) -> list[Found]:
        """
        :param records: What the rule reads.
        :return: The same as :meth:`found_in_python`, decided by an EQL query.
        """

    @abstractmethod
    def hit(self, found: Found) -> Hit:
        """
        :param found: Something breaking the rule.
        :return: How it is reported.
        """

    def hits(self, code: RepositoryCode) -> list[Hit]:
        """
        :param code: A repository.
        :return: Everything breaking the rule, by file and line.
        """
        return sorted(
            map(self.hit, self.found_in_python(self.records(code))),
            key=lambda hit: hit.order,
        )
