"""
What each function of a commit does, with the evidence for every fact.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePosixPath

from basstler.code_catalogue.catalogue import (
    CommitCatalogueReader,
    PausedGarbageCollection,
)
from basstler.code_catalogue.effects.analysis import CommitReading
from basstler.code_catalogue.effects.certainty import (
    Assumption,
    Certainty,
    OpenReason,
)
from basstler.code_catalogue.effects.code_units import CodeUnit
from basstler.code_catalogue.effects.knowledge import SummaryTopic
from basstler.code_catalogue.effects.observations import (
    Aspect,
    Effect,
    Gap,
    Spot,
    UnitSummary,
)
from basstler.code_catalogue.effects.propagation import (
    CommitFacts,
    Evidence,
    UnitFacts,
)
from basstler.code_catalogue.effects.reaching import CallPaths
from basstler.code_catalogue.effects.values import (
    UndecidedSource,
    UnitKey,
    UnknownShape,
    ValueSource,
)
from basstler.code_catalogue.python_source import LineSpan
from basstler.code_catalogue.references import DefinitionPlace
from basstler.json_model import ValidatedJSONModel

# %% records


class EvidenceRecord(ValidatedJSONModel):
    """
    Where a fact comes from, and how certain it is.
    """

    lines: LineSpan
    """
    The lines of the step of the function that does it or calls what does it.
    """

    source: str
    """
    The first line of that step.
    """

    certainty: Certainty
    """
    How certain the fact is.
    """

    through: DefinitionPlace | None = None
    """
    The function that step calls, ``None`` when the step does it itself.
    """

    def line_about(self, subject: str) -> str:
        """
        :param subject: The fact in words.
        :return: It with where it comes from and how certain it is, on one line.
        """
        through = f"  [through {self.through.qualified_name}]" if self.through else ""
        resting = ", ".join((*self.certainty.reasons, *self.certainty.assumptions))
        level = f"{self.certainty.level}{f': {resting}' if resting else ''}"
        return (
            f"{subject} at line {self.lines.first}: {self.source}{through}  ({level})"
        )


class FactRecord(ValidatedJSONModel):
    """
    Something a function can read, change or raise.
    """

    aspect: Aspect
    """
    Which of these it is.
    """

    subject: str
    """
    What is read, changed or raised.
    """

    evidence: EvidenceRecord
    """
    The evidence for it.
    """


class CallRecord(ValidatedJSONModel):
    """
    A call a function makes itself.
    """

    called: DefinitionPlace
    """
    What it calls; without a file when the commit does not hold it.
    """

    evidence: EvidenceRecord
    """
    The evidence for it.
    """

    only_prepares: bool = False
    """
    Whether the call only prepares a generator or coroutine that something else runs.
    """


class OpenStep(ValidatedJSONModel):
    """
    A step whose effects the source does not decide.
    """

    reason: OpenReason
    """
    Why.
    """

    aspects: tuple[Aspect, ...]
    """
    What it leaves open.
    """

    evidence: EvidenceRecord
    """
    Where it is.
    """

    called_name: str | None = None
    """
    The method or outside function called, ``None`` when even the name is open.
    """

    argument: str | None = None
    """
    The parameter whose argument decides it, ``None`` when none does.
    """


class FunctionEffects(ValidatedJSONModel):
    """
    Everything known of what one function, or one module's top level, does.
    """

    function: DefinitionPlace
    """
    Its qualified name and file.
    """

    line: int
    """
    The line it starts at, none for a module.
    """

    calls: tuple[CallRecord, ...]
    """
    What it calls itself.
    """

    facts: tuple[FactRecord, ...]
    """
    What it reads, changes and raises, itself and through what it calls.
    """

    open_steps: tuple[OpenStep, ...]
    """
    What the source does not decide, itself and through what it calls.

    Where one leaves an aspect open, the facts of that aspect may be incomplete.
    """

    result_decided_by: tuple[str, ...]
    """
    Everything outside it that can decide what it returns or yields.
    """

    result_is_open: bool
    """
    Whether something unknown can decide that too.
    """

    complete_if: tuple[Assumption, ...]
    """
    What must hold for the facts to be complete where no step is open.
    """


# %% one function


@dataclass(frozen=True, eq=False)
class FunctionFacts:
    """
    What is known of one unit.
    """

    commit: FactsOfCommit
    """
    The facts of its commit.
    """

    unit: CodeUnit
    """
    The unit.
    """

    @property
    def key(self) -> UnitKey:
        """
        What tells the unit apart.
        """
        return self.unit.key

    @property
    def known(self) -> UnitFacts:
        """
        What it does, itself and through what it calls.
        """
        return self.commit.carried.facts[self.key]

    @cached_property
    def effects(self) -> dict[Effect, Evidence]:
        """
        Everything it reads, changes and raises.
        """
        return {
            shared.fact: evidence
            for shared, evidence in self.known.found.items()
            if isinstance(shared.fact, Effect)
        }

    @cached_property
    def gaps(self) -> dict[Gap, Evidence]:
        """
        Everything the source leaves open.
        """
        return {
            shared.fact: evidence
            for shared, evidence in self.known.found.items()
            if isinstance(shared.fact, Gap)
        }

    def is_complete(self, aspect: Aspect) -> bool:
        """
        :param aspect: One part of what it does.
        :return: Whether, under the assumptions, no fact of that part is missing.
        """
        return not any(aspect in gap.aspects for gap in self.gaps)

    @property
    def summary(self) -> UnitSummary:
        """
        What its callers know of it.
        """
        return self.commit.reading.answers[SummaryTopic(self.key)]

    @cached_property
    def result_sources(self) -> frozenset[ValueSource]:
        """
        Everything outside it that can decide what it returns or yields.
        """
        return self.summary.sources - {UndecidedSource()}

    @property
    def result_is_open(self) -> bool:
        """
        Whether something unknown can decide its result too.
        """
        summary = self.summary
        if self.gaps or UndecidedSource() in summary.sources:
            return True
        return any(
            isinstance(shape, UnknownShape)
            for value in (summary.result, summary.elements)
            for shape in value.shapes
        )

    def evidence_record(
        self, spot: Spot, certainty: Certainty, through: UnitKey | None = None
    ) -> EvidenceRecord:
        """
        :param spot: A step.
        :param certainty: How certain what it does is.
        :param through: The unit it calls to do it.
        :return: The evidence as written out.
        """
        return EvidenceRecord(
            spot.lines,
            self.source_at(spot),
            certainty,
            None if through is None else through.place,
        )

    def source_at(self, spot: Spot) -> str:
        """
        :param spot: A step.
        :return: The first line of its source.
        """
        line = self.unit.reader.module.source.lines[spot.lines.first - 1].encode()
        end = spot.end_column if spot.lines.first == spot.lines.last else None
        return line[spot.column : end].decode().strip()

    def calls(self) -> Iterator[CallRecord]:
        """
        :return: What it calls itself.
        """
        observed = self.commit.reading.observed[self.key]
        found = [
            (edge.callee.place, occurrence, False)
            for (edge, _guards), occurrence in observed.calls.items()
            if edge.through is None
        ]
        found += [
            (key.place, occurrence, True)
            for key, occurrence in observed.prepared.items()
        ]
        found += [
            (DefinitionPlace(call.path), occurrence, False)
            for call, occurrence in observed.outside_calls.items()
        ]
        best = {}
        for place, occurrence, is_later in found:
            known = best.get((place, is_later))
            if known is None or occurrence.rank < known.rank:
                best[place, is_later] = occurrence
        for (place, is_later), occurrence in best.items():
            yield CallRecord(
                place,
                self.evidence_record(occurrence.spot, occurrence.certainty),
                is_later,
            )

    def record(self) -> FunctionEffects:
        """
        :return: Everything known of it, as written out.
        """
        return FunctionEffects(
            self.key.place,
            self.key.line,
            tuple(self.calls()),
            tuple(
                sorted(
                    (
                        FactRecord(
                            effect.aspect,
                            effect.description,
                            self.evidence_record(
                                evidence.spot, evidence.certainty, evidence.through
                            ),
                        )
                        for effect, evidence in self.effects.items()
                    ),
                    key=lambda one: (one.aspect, one.subject),
                )
            ),
            tuple(
                OpenStep(
                    gap.reason,
                    tuple(sorted(gap.aspects)),
                    self.evidence_record(
                        evidence.spot, evidence.certainty, evidence.through
                    ),
                    gap.called_name,
                    gap.argument,
                )
                for gap, evidence in self.gaps.items()
            ),
            tuple(sorted(source.description for source in self.result_sources)),
            self.result_is_open,
            tuple(sorted(self.known.assumptions | {Assumption.NO_FAULTS})),
        )


# %% every function


@dataclass(frozen=True, eq=False)
class FactsOfCommit:
    """
    What every function of a commit does.
    """

    carried: CommitFacts
    """
    The facts, each carried to every caller.
    """

    unreadable_files: tuple[PurePosixPath, ...] = ()
    """
    The Python files that could not be read, whose functions are missing.
    """

    @classmethod
    @PausedGarbageCollection()
    def from_reader(cls, reader: CommitCatalogueReader) -> FactsOfCommit:
        """
        :param reader: What reads a commit's catalogue.
        :return: What the commit's functions do.
        """
        reading = CommitReading.of_modules(reader.modules.values(), reader.resolver)
        reading.read_all()
        return cls(
            CommitFacts.from_reading(reading),
            tuple(unreadable.file for unreadable in reader.unreadable_files),
        )

    @property
    def reading(self) -> CommitReading:
        """
        What each function was seen to do alone.
        """
        return self.carried.reading

    @cached_property
    def call_paths(self) -> CallPaths:
        """
        How they come to call each other.
        """
        return CallPaths(self.reading)

    @cached_property
    def functions(self) -> dict[UnitKey, FunctionFacts]:
        """
        Every function, lambda and module top level.
        """
        return {
            key: FunctionFacts(self, unit) for key, unit in self.reading.units.items()
        }

    def named(self, qualified_name: str) -> tuple[FunctionFacts, ...]:
        """
        :param qualified_name: A qualified name.
        :return: Every function of that name, a module's top level included.
        """
        return tuple(
            function
            for key, function in self.functions.items()
            if key.place.qualified_name == qualified_name
        )

    @staticmethod
    def is_top_level(function: FunctionFacts) -> bool:
        """
        :param function: A unit.
        :return: Whether it is the top level of a module.
        """
        return isinstance(function.unit.node, ast.Module)
