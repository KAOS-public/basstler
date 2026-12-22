"""
What a question about a commit's code is answered with.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePosixPath

from basstler.code_catalogue.comparison import UnmatchedReason
from basstler.code_catalogue.definitions import AnyDefinition
from basstler.code_catalogue.references import UnknownReason

# %% why a definition is undecided


class UndecidedReason(StrEnum):
    """
    Why a class may inherit from another though each base it names is known.
    """

    ALIAS = "alias"
    """
    A base is a value a module assigns, which may be another name of a class.
    """

    UNDECIDED_BASE = "undecided base"
    """
    A base is itself undecided.
    """

    BASE_OUTSIDE_COMMIT = "base outside the commit"
    """
    A base is, like the class asked about, not defined by the commit, so what that base
    inherits from is not read.
    """


# %% the parts of an answer


@dataclass(frozen=True)
class Finding:
    """
    A definition a question asks for.
    """

    definition: AnyDefinition
    """
    The definition.
    """

    part: str | None = None
    """
    The part of it that makes it an answer, as written, ``None`` for the whole of it.
    """

    @property
    def line(self) -> str:
        """
        The finding on one line: the definition's name, the part and where it is.
        """
        part = "" if self.part is None else f"  ({self.part})"
        return (
            f"{self.definition.qualified_name}{part}  "
            f"{self.definition.file}:{self.definition.lines.first}"
        )


@dataclass(frozen=True)
class UndecidedFinding(Finding):
    """
    A definition the source does not say whether the question asks for.
    """

    reason: UnknownReason | UndecidedReason | UnmatchedReason = UnknownReason.NOT_A_NAME
    """
    Why it is undecided.
    """

    @property
    def line(self) -> str:
        """
        :attr:`Finding.line`, with the reason.
        """
        return f"{super().line}  {self.reason}"


# %% the answer


@dataclass(frozen=True)
class Answer:
    """
    What the source shows a question asks for, and what it leaves open.
    """

    findings: tuple[Finding, ...]
    """
    The definitions the source shows, in the catalogue's order.
    """

    undecided: tuple[UndecidedFinding, ...] = ()
    """
    The definitions that may belong to the answer, in the catalogue's order.
    """

    unannotated: int = 0
    """
    How many values the question covers have no annotation, so may hold any type.
    """

    unreadable_files: tuple[PurePosixPath, ...] = ()
    """
    The Python files asked about that cannot be read, whose definitions may all belong
    to the answer.
    """

    @property
    def lines(self) -> Iterator[str]:
        """
        The answer as text.
        """
        yield f"{len(self.findings)} found"
        for finding in self.findings:
            yield f"  {finding.line}"
        if self.undecided:
            yield f"{len(self.undecided)} undecided, each with the reason"
            for finding in self.undecided:
                yield f"  {finding.line}"
        if self.unannotated:
            yield f"{self.unannotated} more have no annotation, so may hold any type"
        if self.unreadable_files:
            yield (
                f"{len(self.unreadable_files)} files cannot be read, so what they hold "
                f"is not in the answer"
            )
            for file in self.unreadable_files:
                yield f"  {file}"
