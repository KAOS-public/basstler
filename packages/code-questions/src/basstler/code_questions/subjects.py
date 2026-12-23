"""
What a question about functions can ask them to read or change.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from functools import singledispatchmethod
from typing import Self

from basstler.class_property import classproperty
from basstler.code_catalogue.definitions import StaticTruth
from basstler.code_catalogue.effects.class_table import ClassTable
from basstler.code_catalogue.effects.facts import FunctionFacts
from basstler.code_catalogue.effects.observations import (
    Effect,
    ObjectChange,
    SourceRead,
    VariableChange,
    WorldChange,
)
from basstler.code_catalogue.effects.values import (
    ArgumentOrigin,
    ArgumentSource,
    EnclosingVariableOrigin,
    EnclosingVariableSource,
    FieldSource,
    ModuleValueOrigin,
    ModuleValueSource,
    Origin,
    UndecidedOrigin,
    ValueSource,
    WorldPart,
    WorldSource,
)
from basstler.code_catalogue.references import DefinitionPlace
from basstler.code_questions.exceptions import SubjectNotUnderstood

# %% what an effect is about


@dataclass(frozen=True)
class AffectedThing:
    """
    What one effect reads or changes, or one input of a result is.
    """

    origin: Origin | None = None
    """
    The object or variable, ``None`` for a part of the outside world.
    """

    field: DefinitionPlace | None = None
    """
    The field of that object, ``None`` when it is about the object's own content.
    """

    world_part: WorldPart | None = None
    """
    The part of the outside world, ``None`` for anything in the program.
    """

    is_changed_object: bool = False
    """
    Whether the object itself is changed, which others may know by another name.
    """

    @singledispatchmethod
    @classmethod
    def from_effect(cls, effect: Effect) -> Self:
        """
        :param effect: Something a function reads or changes.
        :return: What it is about.
        """
        raise NotImplementedError(effect)

    @from_effect.register
    @classmethod
    def from_object_change(cls, effect: ObjectChange) -> Self:
        """
        As :meth:`from_effect`.
        """
        return cls(effect.changed.origin, effect.field, is_changed_object=True)

    @from_effect.register
    @classmethod
    def from_variable_change(cls, effect: VariableChange) -> Self:
        """
        As :meth:`from_effect`.
        """
        return cls(effect.variable)

    @from_effect.register
    @classmethod
    def from_world_change(cls, effect: WorldChange) -> Self:
        """
        As :meth:`from_effect`.
        """
        return cls(world_part=effect.part)

    @from_effect.register
    @classmethod
    def from_reading(cls, effect: SourceRead) -> Self:
        """
        As :meth:`from_effect`.
        """
        holder = None if effect.holder is None else effect.holder.origin
        return cls.from_source(effect.source, holder)

    @classmethod
    def from_source(cls, source: ValueSource, holder: Origin | None = None) -> Self:
        """
        :param source: Something that may decide a value.
        :param holder: The object holding it, where it is a field of a known one.
        :return: That thing.
        """
        match source:
            case FieldSource():
                return cls(holder or UndecidedOrigin(), source.field)
            case ArgumentSource():
                return cls(ArgumentOrigin(source.name))
            case ModuleValueSource():
                return cls(ModuleValueOrigin(source.place))
            case EnclosingVariableSource():
                return cls(EnclosingVariableOrigin(source.unit, source.name))
            case WorldSource():
                return cls(world_part=source.part)
        raise NotImplementedError(source)

    @property
    def may_have_other_names(self) -> bool:
        """
        Whether it is a changed object that only the callers know the origin of.
        """
        return self.is_changed_object and isinstance(
            self.origin, (ArgumentOrigin, EnclosingVariableOrigin, UndecidedOrigin)
        )


# %% what can be asked for


@dataclass(frozen=True)
class Subject(ABC):
    """
    What a question asks functions to read or change.
    """

    text: str
    """
    How the question writes it.
    """

    @classmethod
    @abstractmethod
    def reads(cls, text: str) -> bool:
        """
        :param text: A subject as written.
        :return: Whether it names a subject of this kind.
        """

    @classproperty
    @abstractmethod
    def written_as(cls) -> tuple[str, ...]:
        """
        The words or forms it is written as.
        """

    @abstractmethod
    def covers(self, thing: AffectedThing, function: FunctionFacts) -> StaticTruth:
        """
        :param thing: Something a function reads or changes.
        :param function: The function.
        :return: Whether it is what is asked for.
        """

    @classmethod
    def kinds(cls) -> Iterator[type[Subject]]:
        """
        :return: Every kind of subject, the one read last at the end.
        """
        for kind in cls.__subclasses__():
            yield from kind.kinds()
            if not kind.__abstractmethods__:
                yield kind

    @staticmethod
    def from_text(text: str) -> Subject:
        """
        :param text: A subject as written.
        :return: The subject.
        :raises SubjectNotUnderstood: If no kind of subject is written so.
        """
        for kind in Subject.kinds():
            if kind.reads(text):
                return kind(text)
        raise SubjectNotUnderstood(
            text, tuple(form for kind in Subject.kinds() for form in kind.written_as)
        )


class SubjectOfOneWord(Subject, ABC):
    """
    A subject written as a word of its own.
    """

    @classmethod
    def reads(cls, text: str) -> bool:
        return text in cls.written_as


class Anything(SubjectOfOneWord):
    """
    Whatever outlives the call.
    """

    @classproperty
    def written_as(cls) -> tuple[str, ...]:
        return ("anything",)

    def covers(self, thing: AffectedThing, function: FunctionFacts) -> StaticTruth:
        return StaticTruth.YES


class OutsideWorld(SubjectOfOneWord):
    """
    Anything outside the program's own objects.
    """

    @classproperty
    def written_as(cls) -> tuple[str, ...]:
        return ("outside",)

    def covers(self, thing: AffectedThing, function: FunctionFacts) -> StaticTruth:
        if thing.world_part is not None:
            return StaticTruth.YES
        if thing.is_changed_object and isinstance(thing.origin, UndecidedOrigin):
            return StaticTruth.UNKNOWN
        return StaticTruth.NO


class PartOfOutsideWorld(SubjectOfOneWord):
    """
    One part of the outside world, which another program started may touch too.
    """

    @classproperty
    def written_as(cls) -> tuple[str, ...]:
        return tuple(WorldPart)

    def covers(self, thing: AffectedThing, function: FunctionFacts) -> StaticTruth:
        if thing.world_part == self.text:
            return StaticTruth.YES
        is_open = thing.world_part is WorldPart.PROCESSES or (
            thing.is_changed_object and isinstance(thing.origin, UndecidedOrigin)
        )
        return StaticTruth.UNKNOWN if is_open else StaticTruth.NO


class AnyArgument(SubjectOfOneWord):
    """
    An argument, or something it holds.
    """

    @classproperty
    def written_as(cls) -> tuple[str, ...]:
        return ("arguments",)

    def covers(self, thing: AffectedThing, function: FunctionFacts) -> StaticTruth:
        if isinstance(thing.origin, ArgumentOrigin):
            return StaticTruth.YES
        is_open = isinstance(thing.origin, (UndecidedOrigin, EnclosingVariableOrigin))
        return StaticTruth.UNKNOWN if is_open else StaticTruth.NO


class OwnObject(SubjectOfOneWord):
    """
    The object a method is called on, or something it holds.
    """

    @classproperty
    def written_as(cls) -> tuple[str, ...]:
        return ("own_object",)

    def covers(self, thing: AffectedThing, function: FunctionFacts) -> StaticTruth:
        if (
            isinstance(thing.origin, ArgumentOrigin)
            and thing.origin.name == function.unit.receiver_name
        ):
            return StaticTruth.YES
        is_open = isinstance(thing.origin, (UndecidedOrigin, EnclosingVariableOrigin))
        return StaticTruth.UNKNOWN if is_open else StaticTruth.NO


class ModuleState(SubjectOfOneWord):
    """
    A value a module or a class body binds, or something it holds.
    """

    @classproperty
    def written_as(cls) -> tuple[str, ...]:
        return ("module_state",)

    def covers(self, thing: AffectedThing, function: FunctionFacts) -> StaticTruth:
        if isinstance(thing.origin, ModuleValueOrigin):
            return StaticTruth.YES
        return StaticTruth.UNKNOWN if thing.may_have_other_names else StaticTruth.NO


class NamedSubject(Subject):
    """
    One field, module value, argument or variable, or all of a class or module.
    """

    @classproperty
    def written_as(cls) -> tuple[str, ...]:
        return ("package.module.VALUE", "package.module.Class.field", "'argument name'")

    @classmethod
    def reads(cls, text: str) -> bool:
        return "." in text or " " in text

    @property
    def owner_and_name(self) -> tuple[str, str]:
        """
        What defines it, and its own name there.
        """
        owner, _, name = self.text.rpartition(".")
        return owner, name

    def is_name_of(self, place: DefinitionPlace, classes: ClassTable) -> bool:
        """
        :param place: A definition.
        :param classes: The classes of its commit.
        :return: Whether it is the one named, is in it, or is the same field of a class
            that inherits from its class or the other way round.
        """
        if f"{place.qualified_name}.".startswith(f"{self.text}."):
            return True
        owner, name = self.owner_and_name
        other_owner, _, other_name = place.qualified_name.rpartition(".")
        return name == other_name and classes.are_related(owner, other_owner)

    def covers(self, thing: AffectedThing, function: FunctionFacts) -> StaticTruth:
        classes = function.commit.reading.classes
        origin, field = thing.origin, thing.field
        is_named = (
            (field is not None and self.is_name_of(field, classes))
            or (
                isinstance(origin, ModuleValueOrigin)
                and self.is_name_of(origin.place, classes)
            )
            or (origin is not None and origin.description == self.text)
        )
        if is_named:
            return StaticTruth.YES
        owner, name = self.owner_and_name
        if field is not None and owner in classes.places_by_name:
            is_open = field.qualified_name == name
        else:
            is_open = thing.may_have_other_names
        return StaticTruth.UNKNOWN if is_open else StaticTruth.NO
