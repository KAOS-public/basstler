"""
Reading every unit of a commit until what they show of each other stands still.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable
from dataclasses import dataclass, field

from basstler.code_catalogue.effects.certainty import Certainty, OpenReason
from basstler.code_catalogue.effects.class_table import ClassTable
from basstler.code_catalogue.effects.code_units import (
    ClassCode,
    CodeCollector,
    CodeUnit,
)
from basstler.code_catalogue.effects.knowledge import CommitKnowledge, SummaryTopic
from basstler.code_catalogue.effects.library import Library
from basstler.code_catalogue.effects.observations import (
    Gap,
    Observations,
    Occurrence,
    Spot,
    UnitSummary,
)
from basstler.code_catalogue.effects.statement_reading import StatementReading
from basstler.code_catalogue.effects.values import UnitKey, Value
from basstler.code_catalogue.python_source import LiftedLimits, LineSpan
from basstler.code_catalogue.resolution import ImportResolver
from basstler.code_catalogue.source_module import SourceModule

# %% reading


@dataclass
class CommitReading(CommitKnowledge):
    """
    Reads every unit, each again whenever something it rests on changes.
    """

    deepest: int = 40
    """
    How many units may wait for one another to be read first.
    """

    most_readings: int = 40
    """
    How often one unit is read before it is given up on.
    """

    observed: dict[UnitKey, Observations] = field(default_factory=dict)
    """
    What the last reading of each unit found.
    """

    observed_for_some_callers: dict[UnitKey, Observations] = field(default_factory=dict)
    """
    What each unit does besides when a caller passes a part of the outside world.
    """

    finished: dict[UnitKey, int] = field(default_factory=dict)
    """
    The place of each unit in the order their first readings ended, which puts most
    units after those they call.
    """

    being_read: set[UnitKey] = field(default_factory=set)
    """
    The units whose reading is under way.
    """

    @classmethod
    def of_modules(
        cls, modules: Iterable[SourceModule], imports: ImportResolver
    ) -> CommitReading:
        """
        :param modules: Every file of a commit that parses.
        :param imports: What follows their imports.
        :return: The reading, not yet started.
        """
        units: list[CodeUnit] = []
        classes: list[ClassCode] = []
        for module in modules:
            CodeCollector(module, imports, units, classes).collect()
        library = Library.shipped()
        return cls(
            {unit.key: unit for unit in units},
            ClassTable.from_code(classes, units, library),
            library,
        )

    @LiftedLimits()
    def read_all(self) -> None:
        """
        Read every unit until nothing changes.
        """
        for key in self.units:
            self.read_first(key)
        self.settle()

    def settle(self) -> None:
        """
        Read outdated units until there are none, in rounds that go from those others
        call to those calling them.
        """
        place = 0
        while self.outdated:
            waiting = {key: self.finished.get(key, 0) for key in self.outdated}
            ahead = [one for one in waiting.values() if one > place]
            place = min(ahead or waiting.values())
            key = next(key for key, one in waiting.items() if one == place)
            del self.outdated[key]
            self.read(key)

    def read_first(self, key: UnitKey) -> None:
        if key in self.readings:
            return
        if len(self.being_read) >= self.deepest:
            self.outdated[key] = None
            return
        self.read(key)

    def read(self, key: UnitKey) -> None:
        """
        Read a unit.

        :param key: The unit.
        """
        if self.readings[key] > self.most_readings or key in self.being_read:
            return
        self.readings[key] += 1
        self.being_read.add(key)
        reading = StatementReading(self, self.units[key])
        reading.read()
        self.being_read.discard(key)
        self.finished.setdefault(key, len(self.finished))
        self.observed[key] = reading.observed
        self.observed_for_some_callers[key] = reading.for_some_callers
        if self.readings[key] > self.most_readings:
            self.give_up(key)

    def give_up(self, key: UnitKey) -> None:
        """
        Leave everything a unit does open.

        :param key: The unit.
        """
        node = self.units[key].node
        observed = self.observed[key]
        lines = (
            LineSpan(1, 1)
            if isinstance(node, ast.Module)
            else LineSpan(node.lineno, node.lineno)
        )
        reason = OpenReason.TOO_COMPLEX
        observed.gaps[Gap(reason), ()] = Occurrence(
            Spot(lines, 0, 0), Certainty.resting_on((), (reason,))
        )
        unknown = Value.unknown(reason)
        known = self.answers[SummaryTopic(key)]
        self.tell(
            SummaryTopic(key),
            UnitSummary(unknown, unknown, unknown, known.stored, known.deferred),
        )
