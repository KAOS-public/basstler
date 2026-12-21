"""
What a question about a commit's code is answered with.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from basstler.code_catalogue.definitions import AnyDefinition
from basstler.code_catalogue.references import UnknownReason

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

    reason: UnknownReason = UnknownReason.NOT_A_NAME
    """
    Why what the part refers to is unknown.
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

    @property
    def lines(self) -> Iterator[str]:
        """
        The answer as text.
        """
        yield f"{len(self.findings)} found"
        for finding in self.findings:
            yield f"  {finding.line}"
        if self.undecided:
            yield f"{len(self.undecided)} undecided: what they refer to is unknown"
            for finding in self.undecided:
                yield f"  {finding.line}"
        if self.unannotated:
            yield f"{self.unannotated} more have no annotation, so may hold any type"
