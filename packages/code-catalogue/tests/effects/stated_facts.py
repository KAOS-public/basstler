"""
What the docstrings of the sample functions state, and what is found of each.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Self

from basstler.code_catalogue.effects.certainty import CertaintyLevel
from basstler.code_catalogue.effects.facts import EvidenceRecord, FunctionFacts


class StatedLine(StrEnum):
    """
    What each line of a sample's docstring lists.
    """

    CALLS = "calls"
    READS = "reads"
    CHANGES = "changes"
    RAISES = "raises"
    OPEN = "open"


@dataclass(frozen=True)
class StatedFacts:
    """
    Everything one function does, each fact marked with ``?`` where it is not certain.
    """

    facts: dict[StatedLine, frozenset[str]] = field(default_factory=dict)
    """
    What each line lists, no entry for one that lists nothing.
    """

    @classmethod
    def in_docstring(cls, function: FunctionFacts) -> Self:
        """
        :param function: A sample function.
        :return: What its docstring states.
        """
        stated = {}
        for line in (ast.get_docstring(function.unit.node) or "").splitlines():
            name, separator, facts = line.partition(": ")
            if separator:
                stated[StatedLine(name)] = frozenset(facts.split(", "))
        return cls(stated)

    @classmethod
    def found_of(cls, function: FunctionFacts) -> Self:
        """
        :param function: A sample function.
        :return: What the source is found to show.
        """
        record = function.record()
        found: dict[StatedLine, set[str]] = {}
        for call in record.calls:
            found.setdefault(StatedLine.CALLS, set()).add(
                call.called.qualified_name + cls.mark(call.evidence)
            )
        for fact in record.facts:
            found.setdefault(StatedLine(fact.aspect), set()).add(
                fact.subject + cls.mark(fact.evidence)
            )
        for step in record.open_steps:
            found.setdefault(StatedLine.OPEN, set()).add(
                " ".join(filter(None, (step.reason, step.called_name or step.argument)))
            )
        return cls({line: frozenset(facts) for line, facts in found.items()})

    @staticmethod
    def mark(evidence: EvidenceRecord) -> str:
        """
        :param evidence: The evidence for a fact.
        :return: What a docstring puts behind it.
        """
        return "?" if evidence.certainty.level is CertaintyLevel.UNKNOWN else ""
