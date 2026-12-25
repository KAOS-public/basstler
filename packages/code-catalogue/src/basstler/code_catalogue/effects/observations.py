"""
What reading one unit alone finds: its effects, its calls and what it leaves open.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import StrEnum

from basstler.code_catalogue.effects.certainty import (
    Assumption,
    Certainty,
    OpenReason,
)
from basstler.code_catalogue.effects.values import (
    ObjectReference,
    Origin,
    UnitKey,
    Value,
    ValueSource,
    WorldPart,
)
from basstler.code_catalogue.python_source import LineSpan
from basstler.code_catalogue.references import DefinitionPlace

# %% handlers


@dataclass(frozen=True, slots=True)
class Handler:
    """
    An ``except`` clause.
    """

    caught: tuple[DefinitionPlace, ...] | None
    """
    The classes it names, ``None`` when the source does not decide them.
    """

    raises_again: bool = False
    """
    Whether some path through it raises what it caught.
    """


@dataclass(frozen=True, slots=True)
class Guard:
    """
    What stands between a step and the code outside a ``try`` or ``with`` around it.
    """

    handlers: tuple[Handler, ...] = ()
    """
    Its handlers, in order.
    """

    may_discard: bool = False
    """
    Whether something else may keep an exception from leaving.
    """

    may_replace: bool = False
    """
    Whether other code runs before an exception leaves, which may raise another one.
    """

    ends_suspended_unit: bool = False
    """
    Whether it is the end of a generator or coroutine, where Python replaces an exception
    that would look like its regular end.
    """

    @property
    def may_catch(self) -> bool:
        """
        Whether some exception does not get past it.
        """
        return self.may_discard or bool(self.handlers)


# %% effects


class Aspect(StrEnum):
    """
    One part of what a function does.
    """

    CALLS = "calls"
    """
    What it calls.
    """

    READS = "reads"
    """
    What it reads.
    """

    CHANGES = "changes"
    """
    What it changes.
    """

    RAISES = "raises"
    """
    What it raises.
    """


EVERY_ASPECT = frozenset(Aspect)
"""
All that an unknown call leaves open.
"""


@dataclass(frozen=True, slots=True)
class Effect(ABC):
    """
    Something a step reads, changes or raises.
    """

    @property
    @abstractmethod
    def aspect(self) -> Aspect:
        """
        The part of what a function does it belongs to.
        """

    @property
    @abstractmethod
    def description(self) -> str:
        """
        What is read, changed or raised, in words.
        """


@dataclass(frozen=True, slots=True)
class SourceRead(Effect):
    """
    A field, module value, enclosing variable or part of the outside world read.
    """

    source: ValueSource
    """
    What is read.
    """

    holder: ObjectReference | None = None
    """
    The object holding a field read, ``None`` for anything else.
    """

    @property
    def aspect(self) -> Aspect:
        return Aspect.READS

    @property
    def description(self) -> str:
        read = self.source.description
        return read if self.holder is None else f"{read} of {self.holder.description}"


@dataclass(frozen=True, slots=True)
class ObjectChange(Effect):
    """
    A change of an object.
    """

    changed: ObjectReference
    """
    The object.
    """

    field: DefinitionPlace | None = None
    """
    The field changed, ``None`` for the object's own content, as of a list.
    """

    @property
    def aspect(self) -> Aspect:
        return Aspect.CHANGES

    @property
    def description(self) -> str:
        changed = self.changed.description
        if self.field is None:
            return changed
        return f"field {self.field.qualified_name} of {changed}"


@dataclass(frozen=True, slots=True)
class VariableChange(Effect):
    """
    A new value for a variable outside the unit.
    """

    variable: Origin
    """
    The variable.
    """

    @property
    def aspect(self) -> Aspect:
        return Aspect.CHANGES

    @property
    def description(self) -> str:
        return self.variable.description


@dataclass(frozen=True, slots=True)
class WorldChange(Effect):
    """
    A change of the outside world.
    """

    part: WorldPart
    """
    Which part.
    """

    @property
    def aspect(self) -> Aspect:
        return Aspect.CHANGES

    @property
    def description(self) -> str:
        return self.part.value


@dataclass(frozen=True, slots=True)
class ExceptionRaised(Effect):
    """
    An exception raised.
    """

    class_place: DefinitionPlace
    """
    Its class.
    """

    is_exact: bool = True
    """
    Whether it is no instance of a subclass.
    """

    @property
    def aspect(self) -> Aspect:
        return Aspect.RAISES

    @property
    def description(self) -> str:
        name = self.class_place.qualified_name
        return name if self.is_exact else f"{name} or a subclass"


# %% what is left open


@dataclass(frozen=True, slots=True)
class Gap:
    """
    Something a step may do that the source does not decide.
    """

    reason: OpenReason
    """
    Why it is open.
    """

    aspects: frozenset[Aspect] = EVERY_ASPECT
    """
    What it leaves open.
    """

    called_name: str | None = None
    """
    The method it calls on something of unknown class, or the dotted path of what it
    calls outside the commit; ``None`` when even the name is open.
    """

    may_call_back: bool = True
    """
    Whether what it calls can reach code of the commit no name given here tells of.
    """

    argument: str | None = None
    """
    The parameter a caller's argument for which decides it, ``None`` when none does.
    """


# %% where and how certain


@dataclass(frozen=True, slots=True)
class Spot:
    """
    A place in the source.
    """

    lines: LineSpan
    """
    Its lines.
    """

    column: int
    """
    The column it starts at.
    """

    end_column: int
    """
    The column it ends before, on its last line.
    """


@dataclass(frozen=True, slots=True)
class Occurrence:
    """
    How one step comes to happen.
    """

    spot: Spot
    """
    Where it is.
    """

    certainty: Certainty
    """
    How certain it is that the unit can come to do it.
    """

    guards: tuple[Guard, ...] = ()
    """
    What stands around it, innermost first.
    """

    @property
    def rank(self) -> tuple[tuple[int, int, int], int, int, int]:
        """
        Its place among the occurrences of one thing, the most telling first.
        """
        return (
            self.certainty.rank,
            len(self.guards),
            self.spot.lines.first,
            self.spot.column,
        )


# %% calls


@dataclass(frozen=True, slots=True)
class PassedValue:
    """
    What a call hands to one parameter.
    """

    references: frozenset[ObjectReference] = frozenset()
    """
    The objects it may be.
    """

    held: frozenset[ObjectReference] = frozenset()
    """
    The objects reached through it.
    """

    is_open: bool = True
    """
    Whether it may be something of unknown class besides the caller's own parameters.
    """

    parameters: frozenset[str] = frozenset()
    """
    The caller's own parameters of unknown class it may be.
    """

    certainty: Certainty = field(default_factory=Certainty.resting_on)
    """
    How certain it is to be any one of the objects.
    """

    exact_class: DefinitionPlace | None = None
    """
    The class of the commit it is surely created from, or is itself; ``None`` when that
    is not known.
    """

    @property
    def certainty_within(self) -> Certainty:
        """
        How certain any one object reached through it is the one a step handles.
        """
        reasons = (OpenReason.UNKNOWN_OBJECT,) if len(self.held) > 1 else ()
        return self.certainty.combined_with(Certainty.resting_on((), reasons))


@dataclass(frozen=True, slots=True)
class MethodLookup:
    """
    How the class of the object a method runs on decides which method a step in it calls.
    """

    name: str
    """
    The name of the method looked for.
    """

    after: DefinitionPlace | None = None
    """
    The class whose bases ``super()`` looks in, ``None`` to look in every class.
    """

    is_of_new_object: bool = False
    """
    Whether the step creates another object of that class, on which the method runs.
    """


@dataclass(frozen=True, slots=True)
class CallEdge:
    """
    A call of a unit of the commit.
    """

    callee: UnitKey
    """
    The unit called.
    """

    arguments: tuple[tuple[str, PassedValue], ...] = ()
    """
    What each parameter receives.
    """

    variables: tuple[tuple[str, PassedValue], ...] = ()
    """
    What each variable of the caller the unit sees as an enclosing one holds.
    """

    through: UnitKey | None = None
    """
    The unit of the commit that makes the call with what the caller gave it, ``None``
    when the caller makes it itself.
    """

    lookup: MethodLookup | None = None
    """
    How the class of the object it is called on decides whether it runs, ``None`` when
    the source names the unit itself.
    """


@dataclass(frozen=True, slots=True)
class OutsideCall:
    """
    A call of something outside the commit.
    """

    path: str
    """
    Its dotted path.
    """


# %% what a caller resolves


class ArgumentUse(StrEnum):
    """
    What a function does with an argument of unknown class.
    """

    CALL = "call"
    """
    Calls it.
    """

    ITERATE = "iterate"
    """
    Iterates over it.
    """

    COLLECT = "collect"
    """
    Makes a list of what its iterator gives, which asks a sequence for its length.
    """

    ITERATE_LATER = "iterate later"
    """
    Hands out something that iterates over it when asked for elements.
    """

    REVERSE = "reverse"
    """
    Iterates over it from its end.
    """

    SPREAD = "spread"
    """
    Reads every key and value of it as a mapping's.
    """

    ADVANCE = "advance"
    """
    Asks it for its next element.
    """

    ENTER = "enter"
    """
    Uses it in a ``with`` statement.
    """

    ENTER_ASYNCHRONOUSLY = "enter asynchronously"
    """
    Uses it in an ``async with`` statement.
    """

    ITERATE_ASYNCHRONOUSLY = "iterate asynchronously"
    """
    Iterates over it with ``async for``.
    """

    AWAIT = "await"
    """
    Awaits it.
    """

    METHOD = "method"
    """
    Calls one of its methods.
    """

    OPERATOR = "operator"
    """
    Applies an operator, whose method may be missing.
    """

    ATTRIBUTE = "attribute"
    """
    Reads one of its attributes, which may be a property.
    """

    KEEP = "keep"
    """
    Assigns it to a field.
    """

    COLLECT_IN_ANOTHER = "collect in another"
    """
    Puts it into a collection.
    """

    CHANGE_IN_PLACE = "change in place"
    """
    Applies an augmented assignment, which changes some objects and replaces others.
    """


@dataclass(frozen=True, slots=True, order=True)
class PassedCount:
    """
    How many arguments a call passes, and which by name.
    """

    positional: int = 0
    """
    The number passed by position.
    """

    keyword_names: tuple[str, ...] = ()
    """
    The names of those passed by name, sorted.
    """

    may_be_more: bool = True
    """
    Whether it may pass others too.
    """


ANY_NUMBER = PassedCount()
"""
Any number of arguments, by position or by name.
"""


@dataclass(frozen=True, slots=True)
class DeferredUse:
    """
    A use of an argument, which its class at each caller decides.
    """

    argument: str
    """
    The parameter's name.
    """

    use: ArgumentUse
    """
    What is done with it.
    """

    names: tuple[str, ...] = ()
    """
    The method, attribute or field used, or an operator's methods, each tried when the class
    does not have those before it; none for the other uses.
    """

    passed: PassedCount = ANY_NUMBER
    """
    What a call of it, or of its method, passes.
    """

    guards: tuple[Guard, ...] = ()
    """
    What stands around the use, innermost first.
    """

    keeper: DefinitionPlace | None = None
    """
    The class whose field keeps it, ``None`` for the other uses.
    """

    is_annotated: bool = False
    """
    Whether the parameter's annotation already tells what is done, unless a caller's
    argument is a part of the outside world.
    """


@dataclass(frozen=True, slots=True)
class StoredValue:
    """
    Something put into an object that outlives the unit.
    """

    target: Origin
    """
    Where the object comes from.
    """

    attribute: str | None
    """
    The attribute it is put in, ``None`` for an element or an unknown attribute.
    """

    value: Value
    """
    What is put there.
    """


@dataclass(frozen=True)
class UnitSummary:
    """
    What a caller needs to know of a unit to read on after calling it.
    """

    result: Value = field(default_factory=Value)
    """
    What it returns, the objects it creates all under one origin; nothing when it is not
    seen to return.
    """

    held: Value = field(default_factory=Value)
    """
    What the objects it creates and returns hold.
    """

    elements: Value = field(default_factory=Value)
    """
    What a generator gives.
    """

    stored: frozenset[StoredValue] = frozenset()
    """
    What it puts into objects its caller gave it, or into module values.
    """

    deferred: frozenset[DeferredUse] = frozenset()
    """
    What it does with arguments of unknown class.
    """

    may_catch_at_yield: bool = False
    """
    Whether a generator may keep an exception thrown in where it yields.
    """

    @property
    def sources(self) -> frozenset[ValueSource]:
        """
        Everything outside the unit that can decide what it returns or yields.
        """
        return self.result.sources | self.elements.sources | self.held.sources


@dataclass
class Observations:
    """
    Everything the reading of one unit has found so far.
    """

    calls: dict[tuple[CallEdge, tuple[Guard, ...]], Occurrence] = field(
        default_factory=dict
    )
    """
    Each call of the commit's code, apart by what stands around it.
    """

    prepared: dict[UnitKey, Occurrence] = field(default_factory=dict)
    """
    Each generator or coroutine function called, which runs only later.
    """

    outside_calls: dict[OutsideCall, Occurrence] = field(default_factory=dict)
    """
    Each call of something outside the commit.
    """

    effects: dict[tuple[Effect, tuple[Guard, ...]], Occurrence] = field(
        default_factory=dict
    )
    """
    Each effect, exceptions apart by what stands around them.
    """

    gaps: dict[tuple[Gap, tuple[Guard, ...]], Occurrence] = field(default_factory=dict)
    """
    Everything left open, apart by what stands around it.
    """

    assumptions: set[Assumption] = field(default_factory=set)
    """
    What must hold for nothing else to happen.
    """

    @property
    def size(self) -> int:
        """
        How many calls of the commit's code, effects and open steps are found so far.
        """
        return len(self.calls) + len(self.effects) + len(self.gaps)

    @staticmethod
    def keep[Key](
        found: dict[Key, Occurrence], key: Key, occurrence: Occurrence
    ) -> None:
        """
        Keep the most telling occurrence of something.

        :param found: What is found so far.
        :param key: The thing.
        :param occurrence: Another occurrence of it.
        """
        known = found.get(key)
        if known is None or occurrence.rank < known.rank:
            found[key] = occurrence
