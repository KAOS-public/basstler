"""
What the units of a commit have shown about each other so far.
"""

from __future__ import annotations

import ast
from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from functools import cache, cached_property
from pathlib import PurePosixPath

from basstler.code_catalogue.effects.certainty import OpenReason
from basstler.code_catalogue.effects.class_table import ClassTable
from basstler.code_catalogue.effects.code_units import CodeUnit
from basstler.code_catalogue.effects.library import Library
from basstler.code_catalogue.effects.observations import UnitSummary
from basstler.code_catalogue.effects.values import (
    NOTHING,
    UNDECIDED_OBJECT,
    ArgumentShape,
    CreatedOrigin,
    FunctionShape,
    InstanceShape,
    LibraryShape,
    ObjectReference,
    Shape,
    Shapes,
    SuspendedShape,
    UnitKey,
    UnknownShape,
    Value,
)
from basstler.code_catalogue.references import DefinitionPlace

# %% questions one unit answers for others


@dataclass(frozen=True, slots=True)
class Topic:
    """
    Something one unit shows and another depends on.
    """


@dataclass(frozen=True, slots=True)
class SummaryTopic(Topic):
    """
    What a call of a unit does for its caller.
    """

    unit: UnitKey
    """
    The unit.
    """


@dataclass(frozen=True, slots=True)
class ModuleValueTopic(Topic):
    """
    What a module or class body binds a name to.
    """

    place: DefinitionPlace
    """
    The name's qualified name and file.
    """


@dataclass(frozen=True, slots=True)
class ReplacementTopic(Topic):
    """
    Whether code outside a module or class binds one of its names.
    """

    place: DefinitionPlace
    """
    The name's qualified name and file.
    """


@dataclass(frozen=True, slots=True)
class VariableTopic(Topic):
    """
    What a function binds a variable to that functions in it see.
    """

    unit: UnitKey
    """
    The function.
    """

    name: str
    """
    The variable's name.
    """


@dataclass(frozen=True, slots=True)
class AttributeTopic(Topic):
    """
    What the commit assigns to an attribute without an annotation.
    """

    name: str
    """
    The attribute's name.
    """

    class_place: DefinitionPlace | None = None
    """
    The class binding it, ``None`` for assignments on objects of unknown class.
    """


# %% what is shared of a value


CREATED_OBJECT = ObjectReference(CreatedOrigin(0))
"""
Stands for every object a unit creates, for its callers.
"""

HELD_DEPTH = 3
"""
How many levels of elements within elements are followed.
"""


class SharedValue:
    """
    Takes from a value what holds outside the unit it was read in.
    """

    @classmethod
    def of(cls, value: Value) -> Value:
        """
        :param value: A value read in one unit.
        :return: What is known of it anywhere.
        """
        return Value(cls.shapes(value.shapes), assumptions=value.assumptions)

    @classmethod
    @cache
    def shapes(cls, shapes: Shapes, depth: int = HELD_DEPTH) -> Shapes:
        """
        :param shapes: What a value may be.
        :param depth: How many levels of elements to keep.
        :return: The same without what only one unit knows.
        """
        return frozenset(cls.shape(shape, depth) for shape in shapes)

    @classmethod
    def shape(cls, shape: Shape, depth: int) -> Shape:
        """
        :param shape: One thing a value may be.
        :param depth: How many levels of elements to keep.
        :return: As :meth:`shapes`.
        """
        if isinstance(shape, ArgumentShape):
            return cls.argument(shape)
        if isinstance(shape, SuspendedShape):
            return replace(shape, site=None)
        if isinstance(shape, (FunctionShape, LibraryShape)) and shape.receiver:
            return replace(shape, receiver=cls.receiver(shape.receiver, depth))
        if isinstance(shape, InstanceShape) and shape.arguments:
            added = cls.added_later(shape)
            return replace(
                shape,
                arguments=tuple(
                    cls.shapes(held, depth - 1) | added for held in shape.arguments
                )
                if depth
                else (),
            )
        return shape

    @classmethod
    def added_later(cls, shape: InstanceShape) -> Shapes:
        """
        :param shape: A collection.
        :return: What other units may put into it besides what it was made with.
        """
        is_fixed = shape.class_place.qualified_name in (
            "builtins.tuple",
            "builtins.frozenset",
        )
        if is_fixed or not shape.is_exact:
            return frozenset()
        return frozenset((UnknownShape(OpenReason.UNKNOWN_CLASS),))

    @classmethod
    def argument(cls, shape: ArgumentShape) -> Shape:
        """
        :param shape: An argument of the unit.
        :return: What is known of it elsewhere.
        """
        return UnknownShape(OpenReason.UNKNOWN_CLASS)

    @classmethod
    def receiver(cls, receiver: Value, depth: int) -> Value:
        """
        :param receiver: What a method is bound to.
        :param depth: How many levels of elements to keep.
        :return: What is known of it elsewhere.
        """
        return Value(
            cls.shapes(receiver.shapes, depth - 1)
            if depth
            else frozenset((UnknownShape(OpenReason.TOO_COMPLEX),)),
            frozenset((UNDECIDED_OBJECT,)),
        )


class ReturnedValue(SharedValue):
    """
    Takes from a value what a caller can make sense of.
    """

    @classmethod
    def added_later(cls, shape: InstanceShape) -> Shapes:
        """
        As :meth:`SharedValue.added_later`, but only the caller can add to it.
        """
        return frozenset()

    @classmethod
    def argument(cls, shape: ArgumentShape) -> Shape:
        """
        As :meth:`SharedValue.argument`, but the caller knows what it gave.
        """
        return shape

    @classmethod
    def receiver(cls, receiver: Value, depth: int) -> Value:
        """
        As :meth:`SharedValue.receiver`, but it stays known which object it is.
        """
        return replace(
            super().receiver(receiver, depth),
            references=cls.references(receiver.references),
        )

    @staticmethod
    def references(
        references: frozenset[ObjectReference],
    ) -> frozenset[ObjectReference]:
        """
        :param references: Objects.
        :return: The same, those the unit creates all as one.
        """
        return frozenset(
            ObjectReference(CREATED_OBJECT.origin, reference.is_within)
            if isinstance(reference.origin, CreatedOrigin)
            else reference
            for reference in references
        )

    @classmethod
    def of(cls, value: Value) -> Value:
        """
        As :meth:`SharedValue.of`, but the objects and what decides them stay known.
        """
        return replace(
            value,
            shapes=cls.shapes(value.shapes),
            references=cls.references(value.references),
        )


# %% the store


@dataclass
class CommitKnowledge(ABC):
    """
    Keeps what every unit has shown, and which units rest on it.
    """

    units: dict[UnitKey, CodeUnit]
    """
    Every unit.
    """

    classes: ClassTable
    """
    Every class.
    """

    library: Library
    """
    What describes the standard library.
    """

    answers: dict[Topic, UnitSummary | Value] = field(default_factory=dict)
    """
    What is known of each topic.
    """

    dependents: dict[Topic, set[UnitKey]] = field(default_factory=dict)
    """
    The units that asked for each topic.
    """

    outdated: dict[UnitKey, None] = field(default_factory=dict)
    """
    The units to read again, since something they asked for changed.
    """

    replaced: set[DefinitionPlace] = field(default_factory=set)
    """
    The names of modules and classes some code of the commit binds from outside them.
    """

    used_as_values: set[UnitKey] = field(default_factory=set)
    """
    The functions some code handles without calling them, so anything may call them.
    """

    @abstractmethod
    def read_first(self, key: UnitKey) -> None:
        """
        Read a unit unless it was read before or is being read.

        :param key: The unit.
        """

    @cached_property
    def units_by_place(self) -> dict[DefinitionPlace, tuple[CodeUnit, ...]]:
        """
        The functions of each qualified name and file.
        """
        found: dict[DefinitionPlace, list[CodeUnit]] = {}
        for unit in self.units.values():
            found.setdefault(unit.key.place, []).append(unit)
        return {place: tuple(units) for place, units in found.items()}

    @cached_property
    def modules_by_file(self) -> dict[PurePosixPath, UnitKey]:
        """
        The top level of each file.
        """
        return {
            unit.key.place.file: unit.key
            for unit in self.units.values()
            if isinstance(unit.node, ast.Module)
        }

    @cached_property
    def bound_elsewhere(self) -> dict[UnitKey, frozenset[str]]:
        """
        The variables of each unit that functions in it, or in its module, bind.
        """
        found: dict[UnitKey, frozenset[str]] = {}
        for unit in self.units.values():
            if unit.global_names:
                module = UnitKey(
                    DefinitionPlace(unit.reader.module.path.name, unit.key.place.file)
                )
                found[module] = found.get(module, frozenset()) | unit.global_names
            for name in unit.nonlocal_names:
                owner = self.owner_of(unit, name)
                if owner is not None:
                    found[owner] = found.get(owner, frozenset()) | {name}
        return found

    @cached_property
    def enclosing_units(self) -> frozenset[UnitKey]:
        """
        The functions others are defined in.
        """
        return frozenset(
            unit.enclosing for unit in self.units.values() if unit.enclosing
        )

    def names_bound_elsewhere(self, unit: CodeUnit) -> frozenset[str]:
        """
        :param unit: A unit.
        :return: Its variables that other units bind.
        """
        return self.bound_elsewhere.get(unit.key, frozenset())

    def owner_of(self, unit: CodeUnit, name: str) -> UnitKey | None:
        """
        :param unit: A unit.
        :param name: A name it takes from a function around it.
        :return: That function, ``None`` when none binds the name.
        """
        around = unit.enclosing
        while around is not None:
            if name in self.units[around].local_names:
                return around
            around = self.units[around].enclosing
        return None

    def ask(self, topic: Topic, asker: UnitKey) -> UnitSummary | Value | None:
        """
        :param topic: What is asked for.
        :param asker: The unit asking.
        :return: What is known of it, ``None`` when nothing is yet.
        """
        self.dependents.setdefault(topic, set()).add(asker)
        return self.answers.get(topic)

    def value(self, topic: Topic, asker: UnitKey) -> Value:
        """
        :param topic: What is asked for.
        :param asker: The unit asking.
        :return: Its value, nothing when none is known yet.
        """
        return self.ask(topic, asker) or NOTHING

    def tell(self, topic: Topic, answer: UnitSummary | Value) -> None:
        """
        :param topic: What is shown.
        :param answer: What is now known of it.
        """
        if self.answers.get(topic) != answer:
            self.answers[topic] = answer
            self.outdate(self.dependents.get(topic, ()))

    def add(self, topic: Topic, value: Value) -> None:
        """
        :param topic: What is shown.
        :param value: One more value it may have.
        """
        known = self.answers.get(topic, NOTHING)
        self.tell(topic, known.joined(SharedValue.of(value)))

    def replace_name(self, place: DefinitionPlace) -> None:
        """
        :param place: A name of a module or class bound from outside it.
        """
        if place not in self.replaced:
            self.replaced.add(place)
            self.outdate(self.dependents.get(ReplacementTopic(place), ()))

    def is_replaced(self, place: DefinitionPlace, asker: UnitKey) -> bool:
        """
        :param place: A name of a module or class.
        :param asker: The unit asking.
        :return: Whether some code read so far binds it from outside.
        """
        self.dependents.setdefault(ReplacementTopic(place), set()).add(asker)
        return place in self.replaced

    def outdate(self, units: Iterable[UnitKey]) -> None:
        """
        :param units: Units to read again.
        """
        self.outdated |= dict.fromkeys(units)
