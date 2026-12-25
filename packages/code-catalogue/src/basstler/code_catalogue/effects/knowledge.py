"""
What the units of a commit have shown about each other so far.
"""

from __future__ import annotations

import ast
from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from functools import cache, cached_property
from pathlib import PurePosixPath

from basstler.code_catalogue.effects.certainty import Assumption, OpenReason
from basstler.code_catalogue.effects.class_table import ClassTable
from basstler.code_catalogue.effects.code_units import CodeUnit
from basstler.code_catalogue.effects.library import Library
from basstler.code_catalogue.effects.observations import UnitSummary
from basstler.code_catalogue.effects.subclass_choice import SubclassChoice
from basstler.code_catalogue.effects.values import (
    NOTHING,
    UNDECIDED_OBJECT,
    ArgumentShape,
    CreatedOrigin,
    FunctionShape,
    ModuleValueOrigin,
    InstanceShape,
    LibraryShape,
    ObjectReference,
    Shape,
    Shapes,
    SuspendedShape,
    UnitKey,
    UnknownShape,
    Value,
    ValueSource,
    WorldOrigin,
    WorldSource,
    UndecidedSource,
    FieldSource,
    ModuleValueSource,
)
from basstler.code_catalogue.references import DefinitionPlace

# %% questions one unit answers for others


@dataclass(frozen=True, slots=True)
class Topic:
    """
    Something one unit shows and another depends on.
    """

    def shared(self, value: Value) -> Value:
        """
        :param value: What a unit shows of it.
        :return: What of that holds in every unit.
        """
        return SharedValue.of(value)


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

    def shared(self, value: Value) -> Value:
        """
        As :meth:`Topic.shared`, but other names of the object stay known.
        """
        return replace(
            SharedValue.of(value),
            references=frozenset(
                reference
                for reference in ReturnedValue.references(value.references)
                if isinstance(
                    reference.origin, (CreatedOrigin, ModuleValueOrigin, WorldOrigin)
                )
            ),
            sources=SharedValue.sources(value.sources),
        )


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

    def shared(self, value: Value) -> Value:
        """
        As :meth:`Topic.shared`, but what decides the value stays known.
        """
        return replace(
            SharedValue.of(value), sources=SharedValue.sources(value.sources)
        )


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


@dataclass(frozen=True, slots=True)
class CollectedPartsTopic(Topic):
    """
    Which parts of the outside world some collection of the commit holds.
    """


@dataclass(frozen=True, slots=True)
class KeptGeneratorTopic(Topic):
    """
    Which generators the commit keeps in fields of one name.
    """

    name: str
    """
    The fields' name.
    """


# %% what is shared of a value


CREATED_OBJECT = ObjectReference(CreatedOrigin(0))
"""
Stands for every object a unit creates, for its callers.
"""

HELD_DEPTH = 2
"""
How many levels of elements within elements are followed.
"""

SETTLING_READINGS = 6
"""
How often a unit is read before elements of what it gives back are left open, since
functions calling each other may nest them without end.
"""


class SharedValue:
    """
    Takes from a value what holds outside the unit it was read in.
    """

    @classmethod
    def of(cls, value: Value, depth: int = HELD_DEPTH) -> Value:
        """
        :param value: A value read in one unit.
        :param depth: How many levels of elements to keep.
        :return: What is known of it anywhere.
        """
        return Value(
            cls.shapes(value.shapes, depth), assumptions=cls.assumptions(value)
        )

    @staticmethod
    def sources(sources: frozenset[ValueSource]) -> frozenset[ValueSource]:
        """
        :param sources: What decides a value in one unit.
        :return: What decides it, as any unit knows it.
        """
        known_everywhere = (ModuleValueSource, WorldSource, FieldSource)
        return frozenset(
            source if isinstance(source, known_everywhere) else UndecidedSource()
            for source in sources
        )

    @classmethod
    def assumptions(cls, value: Value) -> frozenset[Assumption]:
        """
        :param value: A value read in one unit.
        :return: What it rests on, also once collections it may be are told as one.
        """
        if len(cls.shapes(value.shapes)) == len(value.shapes):
            return value.assumptions
        return value.assumptions | {Assumption.BRANCHES_ARE_TAKEN}

    @classmethod
    @cache
    def shapes(cls, shapes: Shapes, depth: int = HELD_DEPTH) -> Shapes:
        """
        :param shapes: What a value may be.
        :param depth: How many levels of elements to keep.
        :return: The same without what only one unit knows.
        """
        return cls.collections_as_one(cls.shape(shape, depth) for shape in shapes)

    @classmethod
    def collections_as_one(cls, shapes: Iterable[Shape]) -> Shapes:
        """
        :param shapes: What a value may be.
        :return: The same, collections of one class as one that holds what any of them
            holds.
        """
        found: set[Shape] = set()
        alike: dict[InstanceShape, tuple[Shapes, ...]] = {}
        for shape in shapes:
            if not isinstance(shape, InstanceShape) or not shape.arguments:
                found.add(shape)
                continue
            blank = replace(shape, arguments=(frozenset(),) * len(shape.arguments))
            known = alike.get(blank, blank.arguments)
            alike[blank] = tuple(
                one | other for one, other in zip(known, shape.arguments, strict=True)
            )
        return frozenset(found).union(
            replace(blank, arguments=tuple(cls.collections_as_one(one) for one in held))
            for blank, held in alike.items()
        )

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
    def of(cls, value: Value, depth: int = HELD_DEPTH) -> Value:
        """
        As :meth:`SharedValue.of`, but the objects and what decides them stay known.
        """
        return replace(
            value,
            shapes=cls.shapes(value.shapes, depth),
            references=cls.references(value.references),
            assumptions=cls.assumptions(value),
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

    readings: Counter[UnitKey] = field(default_factory=Counter)
    """
    How often each unit was read.
    """

    replaced: set[DefinitionPlace] = field(default_factory=set)
    """
    The names of modules and classes some code of the commit binds from outside them.
    """

    used_as_values: set[UnitKey] = field(default_factory=set)
    """
    The functions some code handles without calling them, so anything may call them.
    """

    @cached_property
    def subclass_choice(self) -> SubclassChoice:
        """
        What tells the subclasses a value may be of.
        """
        return SubclassChoice(self.classes)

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
        The top level of each file, as an import runs it.
        """
        return {
            unit.key.place.file: unit.key
            for unit in self.units.values()
            if isinstance(unit.node, ast.Module) and not unit.is_program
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
        key = self.modules_by_file[unit.key.place.file] if unit.is_program else unit.key
        return self.bound_elsewhere.get(key, frozenset())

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
        self.tell(topic, known.joined(topic.shared(value)))

    def depth_told(self, key: UnitKey) -> int:
        """
        :param key: A unit.
        :return: How many levels of elements to tell its callers of.
        """
        return HELD_DEPTH if self.readings[key] <= SETTLING_READINGS else 0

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
