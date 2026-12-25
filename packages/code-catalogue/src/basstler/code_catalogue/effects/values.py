"""
What the source shows about a value: its class, where it comes from, and what decides
it.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Hashable, Iterable
from dataclasses import dataclass, field, fields, is_dataclass, replace
from enum import StrEnum
from functools import cache
from operator import attrgetter

from basstler.code_catalogue.effects.certainty import (
    Assumption,
    Certainty,
    OpenReason,
)
from basstler.code_catalogue.references import DefinitionPlace

# %% where an object comes from


@dataclass(frozen=True, slots=True)
class Origin(ABC):
    """
    Where an object a function handles comes from.
    """

    @property
    @abstractmethod
    def description(self) -> str:
        """
        The object in words.
        """


@dataclass(frozen=True, slots=True)
class ArgumentOrigin(Origin):
    """
    An argument of the function read.
    """

    name: str
    """
    The parameter's name.
    """

    @property
    def description(self) -> str:
        return f"argument {self.name}"


@dataclass(frozen=True, slots=True)
class ModuleValueOrigin(Origin):
    """
    A value a module or class of the commit binds.
    """

    place: DefinitionPlace
    """
    Its qualified name and file.
    """

    @property
    def description(self) -> str:
        return self.place.qualified_name


@dataclass(frozen=True, slots=True)
class EnclosingVariableOrigin(Origin):
    """
    A variable of a function around the one read.
    """

    unit: UnitKey
    """
    The function binding it.
    """

    name: str
    """
    The variable's name.
    """

    @property
    def description(self) -> str:
        return f"variable {self.name} of {self.unit.place.qualified_name}"


@dataclass(frozen=True, slots=True)
class CreatedOrigin(Origin):
    """
    The function read, or what it calls, creates the object while it runs.
    """

    site: int
    """
    A number telling apart the expressions of the function that create objects.
    """

    @property
    def description(self) -> str:
        return "an object it creates"


@dataclass(frozen=True, slots=True)
class UndecidedOrigin(Origin):
    """
    The source does not decide it.
    """

    @property
    def description(self) -> str:
        return "an unknown object"


@dataclass(frozen=True, slots=True)
class ObjectReference:
    """
    An object by where it comes from.
    """

    origin: Origin
    """
    Where it comes from.
    """

    is_within: bool = False
    """
    Whether it is held by the object of that origin instead of being it.
    """

    @property
    def description(self) -> str:
        """
        The object in words.
        """
        origin = self.origin.description
        return f"something held by {origin}" if self.is_within else origin


UNDECIDED_OBJECT = ObjectReference(UndecidedOrigin())
"""
An object of unknown origin.
"""


@cache
def union_of[Member](sets: tuple[frozenset[Member], ...]) -> frozenset[Member]:
    """
    :param sets: Some sets.
    :return: What is in any of them, always the same object for the same sets, which
        makes comparing it fast.
    """
    return frozenset().union(*sets)


@cache
def is_subset[Member](one: frozenset[Member], other: frozenset[Member]) -> bool:
    """
    :param one: A set.
    :param other: A set.
    :return: Whether the other holds all of the first, compared once.
    """
    return one is other or one <= other


@cache
def origins_of(references: frozenset[ObjectReference]) -> frozenset[Origin]:
    """
    :param references: Objects.
    :return: Where they come from.
    """
    return frozenset(reference.origin for reference in references)


# %% what decides a value


@dataclass(frozen=True, slots=True)
class ValueSource(ABC):
    """
    Something outside a function that may decide a value in it.
    """

    @property
    @abstractmethod
    def description(self) -> str:
        """
        The thing in words.
        """


@dataclass(frozen=True, slots=True)
class ArgumentSource(ValueSource):
    """
    An argument.
    """

    name: str
    """
    The parameter's name.
    """

    @property
    def description(self) -> str:
        return f"argument {self.name}"


@dataclass(frozen=True, slots=True)
class FieldSource(ValueSource):
    """
    A field of an object the function did not create.
    """

    field: DefinitionPlace
    """
    The qualified name and file of the field; a bare name where the class is unknown.
    """

    @property
    def description(self) -> str:
        return f"field {self.field.qualified_name}"


@dataclass(frozen=True, slots=True)
class ModuleValueSource(ValueSource):
    """
    A value a module or class binds.
    """

    place: DefinitionPlace
    """
    Its qualified name and file.
    """

    @property
    def description(self) -> str:
        return self.place.qualified_name


@dataclass(frozen=True, slots=True)
class EnclosingVariableSource(ValueSource):
    """
    A variable of a function around it.
    """

    unit: UnitKey
    """
    The function binding it.
    """

    name: str
    """
    The variable's name.
    """

    @property
    def description(self) -> str:
        return f"variable {self.name} of {self.unit.place.qualified_name}"


SourcesOfCaller = ArgumentSource | EnclosingVariableSource
"""
What the caller of a unit may know as something else.
"""


@cache
def sources_of_caller(sources: frozenset[ValueSource]) -> tuple[SourcesOfCaller, ...]:
    """
    :param sources: What decides a value of a unit.
    :return: Those the unit's caller may know as something else.
    """
    return tuple(source for source in sources if isinstance(source, SourcesOfCaller))


class WorldPart(StrEnum):
    """
    A part of the world outside the program's own objects.
    """

    FILES = "files"
    """
    Files and directories.
    """

    ENVIRONMENT = "environment"
    """
    Environment variables.
    """

    PROCESSES = "processes"
    """
    Other programs, which may do anything themselves.
    """

    NETWORK = "network"
    """
    Other computers.
    """

    CLOCK = "clock"
    """
    The time.
    """

    RANDOMNESS = "randomness"
    """
    Random numbers and identifiers.
    """

    STREAMS = "streams"
    """
    The standard input, output and error, and the log.
    """

    INTERPRETER = "interpreter"
    """
    The state of Python itself: loaded modules, the working directory, warnings.
    """


@dataclass(frozen=True, slots=True)
class WorldSource(ValueSource):
    """
    A part of the outside world.
    """

    part: WorldPart
    """
    Which part.
    """

    @property
    def description(self) -> str:
        return self.part.value


@dataclass(frozen=True, slots=True)
class WorldOrigin(Origin):
    """
    An object the interpreter keeps for the whole program.
    """

    part: WorldPart
    """
    The part of the outside world it belongs to.
    """

    path: str
    """
    Its dotted path.
    """

    @property
    def description(self) -> str:
        return self.path


@dataclass(frozen=True, slots=True)
class UndecidedSource(ValueSource):
    """
    Something the source does not decide.
    """

    @property
    def description(self) -> str:
        return "something undecided"


# %% what is known of a value's class


@dataclass(frozen=True, slots=True)
class Shape:
    """
    One thing a value may be.
    """

    def nested_up_to(self, depth: int) -> Shape:
        """
        :param depth: How many levels of what it holds to keep.
        :return: The same, what is held deeper left unknown.
        """
        return self


@cache
def written_out(part: Hashable) -> str:
    """
    :param part: A shape, or something one is made of.
    :return: Its text, the same in every run of the program.
    """
    if isinstance(part, frozenset):
        return f"{{{', '.join(sorted(map(written_out, part)))}}}"
    if isinstance(part, tuple):
        return f"({', '.join(map(written_out, part))})"
    if is_dataclass(part):
        values = tuple(attrgetter(one.name)(part) for one in fields(part))
        return type(part).__name__ + written_out(values)
    return str(part)


Shapes = frozenset[Shape]
"""
Everything a value may be.
"""


@dataclass(frozen=True, slots=True)
class UnitKey:
    """
    One piece of code that runs as a whole: a module, function, lambda or generator
    expression.
    """

    place: DefinitionPlace
    """
    Its qualified name and file.
    """

    line: int = 0
    """
    The line it starts at, none for an imported module; for a module started as the
    program, the line that asks whether it is.
    """

    column: int = 0
    """
    The column it starts at.
    """


@dataclass(frozen=True, slots=True)
class InstanceShape(Shape):
    """
    An instance of a class.
    """

    class_place: DefinitionPlace
    """
    The class.
    """

    arguments: tuple[Shapes, ...] = ()
    """
    What it is annotated to hold, one for each type argument.
    """

    is_exact: bool = True
    """
    Whether it is no instance of a subclass.
    """

    def nested_up_to(self, depth: int) -> Shape:
        """
        As :meth:`Shape.nested_up_to`, for the type arguments.
        """
        if not self.arguments:
            return self
        kept = tuple(
            frozenset(shape.nested_up_to(depth - 1) for shape in held)
            for held in (self.arguments if depth else ())
        )
        return self if kept == self.arguments else replace(self, arguments=kept)


@dataclass(frozen=True, slots=True)
class ClassShape(Shape):
    """
    A class.
    """

    class_place: DefinitionPlace
    """
    The class.
    """

    is_exact: bool = True
    """
    Whether it is no subclass of it.
    """


@dataclass(frozen=True, slots=True)
class HasReceiver(Shape):
    """
    Something callable that may be bound to an object.
    """

    receiver: Value | None = field(default=None, kw_only=True)
    """
    The object or class it is bound to as a method.
    """

    def nested_up_to(self, depth: int) -> Shape:
        """
        As :meth:`Shape.nested_up_to`, for the receiver.
        """
        if self.receiver is None:
            return self
        return replace(self, receiver=self.receiver.nested_up_to(depth))


@dataclass(frozen=True, slots=True)
class FunctionShape(HasReceiver):
    """
    A function of the commit.
    """

    unit: UnitKey
    """
    The function.
    """


@dataclass(frozen=True, slots=True)
class ModuleShape(Shape):
    """
    A module.
    """

    place: DefinitionPlace
    """
    The module.
    """


@dataclass(frozen=True, slots=True)
class LibraryShape(HasReceiver):
    """
    Something outside the commit named by its path.
    """

    path: str
    """
    Its dotted path.
    """


class Suspension(StrEnum):
    """
    What starts code that a call only prepares.
    """

    ITERATION = "iteration"
    """
    A generator runs as its values are asked for.
    """

    AWAITING = "awaiting"
    """
    A coroutine runs when awaited.
    """

    ENTERING = "entering"
    """
    A generator made a context manager runs around the ``with`` block.
    """


@dataclass(frozen=True, slots=True)
class SuspendedShape(Shape):
    """
    A call of the commit's code that has not run yet.
    """

    unit: UnitKey
    """
    The code.
    """

    suspension: Suspension
    """
    What runs it.
    """

    site: int | None
    """
    The expression of the function read that prepared it, whose arguments are known;
    ``None`` when another function did.
    """


@dataclass(frozen=True, slots=True)
class ArgumentShape(Shape):
    """
    Whatever the caller passes, for a parameter without an annotation.
    """

    name: str
    """
    The parameter's name.
    """


@dataclass(frozen=True, slots=True)
class UnknownShape(Shape):
    """
    Something of unknown class.
    """

    reason: OpenReason
    """
    Why it is unknown.
    """


# %% values


@dataclass(frozen=True, slots=True)
class Value:
    """
    What the source shows about a value.
    """

    shapes: Shapes = frozenset()
    """
    Everything it may be; nothing for the value of code that never gets there.
    """

    references: frozenset[ObjectReference] = frozenset()
    """
    The objects it may be, those nothing can change left out.
    """

    sources: frozenset[ValueSource] = frozenset()
    """
    What may decide it.
    """

    assumptions: frozenset[Assumption] = frozenset()
    """
    What its other parts assume.
    """

    reasons: frozenset[OpenReason] = frozenset()
    """
    Why which of its shapes or references holds is not decided.
    """

    @classmethod
    def of(cls, *shapes: Shape, **parts: frozenset) -> Value:
        """
        :param shapes: What a value may be.
        :param parts: Its other fields.
        :return: The value.
        """
        return cls(frozenset(shapes), **parts)

    @classmethod
    def unknown(
        cls, reason: OpenReason, sources: frozenset[ValueSource] = frozenset()
    ) -> Value:
        """
        :param reason: Why nothing is known of a value.
        :param sources: What may decide it.
        :return: The value.
        """
        return cls(
            frozenset((UnknownShape(reason),)), frozenset((UNDECIDED_OBJECT,)), sources
        )

    def joined(self, *others: Value) -> Value:
        """
        :param others: Values that may take its place.
        :return: The value that is one of them.
        """
        every = [self, *(other for other in others if not other.is_part_of(self))]
        if len(every) == 1:
            return self
        return Value(
            union_of(tuple(value.shapes for value in every)),
            union_of(tuple(value.references for value in every)),
            union_of(tuple(value.sources for value in every)),
            union_of(tuple(value.assumptions for value in every)),
            union_of(tuple(value.reasons for value in every)),
        )

    def is_part_of(self, other: Value) -> bool:
        """
        :param other: Another value.
        :return: Whether joining this value to the other adds nothing.
        """
        return self is other or (
            is_subset(self.shapes, other.shapes)
            and is_subset(self.reasons, other.reasons)
            and is_subset(self.assumptions, other.assumptions)
            and is_subset(self.sources, other.sources)
            and is_subset(self.references, other.references)
        )

    def decided_by(self, sources: Iterable[ValueSource]) -> Value:
        """
        :param sources: What else may decide it.
        :return: The value, decided by them too.
        """
        added = self.sources.union(sources)
        return self if added == self.sources else replace(self, sources=added)

    def resting_on(self, other: Value) -> Value:
        """
        :param other: A value this one was found through.
        :return: This value, no more certain than that one.
        """
        if other.assumptions <= self.assumptions and other.reasons <= self.reasons:
            return self
        return replace(
            self,
            assumptions=self.assumptions | other.assumptions,
            reasons=self.reasons | other.reasons,
        )

    def nested_up_to(self, depth: int) -> Value:
        """
        :param depth: How many levels of what it holds to keep.
        :return: The same, what is held deeper left unknown.
        """
        if not depth:
            return replace(
                self, shapes=frozenset((UnknownShape(OpenReason.TOO_COMPLEX),))
            )
        kept = frozenset(shape.nested_up_to(depth - 1) for shape in self.shapes)
        return self if kept == self.shapes else replace(self, shapes=kept)

    @property
    def ordered_shapes(self) -> tuple[Shape, ...]:
        """
        :attr:`shapes` in an order that is the same in every run of the program, for
        steps whose result depends on which is followed first.
        """
        if len(self.shapes) < 2:
            return tuple(self.shapes)
        return tuple(sorted(self.shapes, key=written_out))

    @property
    def is_reached(self) -> bool:
        """
        Whether the code computing it ever finishes.
        """
        return bool(self.shapes)

    @property
    def certainty(self) -> Certainty:
        """
        The certainty of a fact about one of the things it may be.
        """
        is_choice = len(self.shapes) > 1 or len(self.references) > 1
        choice = (Assumption.BRANCHES_ARE_TAKEN,) if is_choice else ()
        return Certainty.resting_on((*self.assumptions, *choice), self.reasons)


NOTHING = Value()
"""
The value of code that is never reached.
"""
