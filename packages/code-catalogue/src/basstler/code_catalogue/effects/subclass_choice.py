"""
Which subclasses of an annotated class a value may be of, by what it is said to hold.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from basstler.code_catalogue.effects.class_table import ClassEntry, ClassTable
from basstler.code_catalogue.effects.type_reading import TypeReading
from basstler.code_catalogue.effects.values import (
    ClassShape,
    InstanceShape,
    Shape,
    Shapes,
)
from basstler.code_catalogue.references import DefinitionPlace

NUMBERS = frozenset(("builtins.int", "builtins.float", "builtins.complex"))
"""
The classes an annotation takes for each other without inheritance.
"""


@dataclass(frozen=True, eq=False)
class SubclassChoice:
    """
    Tells the subclasses a value may be of from those holding something else.
    """

    classes: ClassTable
    """
    The classes of the commit.
    """

    arguments: dict[tuple[DefinitionPlace, DefinitionPlace], tuple[Shapes, ...]] = (
        field(default_factory=dict)
    )
    """
    The answers of :meth:`arguments_given` so far.
    """

    def overriding(
        self, shape: InstanceShape | ClassShape, name: str
    ) -> tuple[ClassEntry, ...]:
        """
        :param shape: What an object is.
        :param name: The name of a member.
        :return: The known subclasses it may be of that define the member anew.
        """
        entries = self.classes.overriding(shape.class_place, name)
        if not isinstance(shape, InstanceShape) or not shape.arguments:
            return entries
        return tuple(entry for entry in entries if self.may_be_of(shape, entry))

    def may_be_of(self, shape: InstanceShape, entry: ClassEntry) -> bool:
        """
        :param shape: What an object is annotated to be.
        :param entry: A subclass of its class.
        :return: Whether what the subclass holds fits the annotation.
        """
        given = self.arguments_given(entry, shape.class_place)
        return len(given) != len(shape.arguments) or all(
            not one
            or not other
            or any(self.may_share(first, second) for first in one for second in other)
            for one, other in zip(given, shape.arguments, strict=True)
        )

    def arguments_given(
        self, entry: ClassEntry, base: DefinitionPlace
    ) -> tuple[Shapes, ...]:
        """
        :param entry: A class.
        :param base: A class it inherits from.
        :return: What its header says the base holds, nothing when it does not say.
        """
        asked = (entry.place, base)
        if asked not in self.arguments:
            self.arguments[asked] = ()
            reading = TypeReading(
                entry.code.reader, entry.code.generic, self.classes, entry.place
            )
            bases = [
                shape
                for written in entry.code.node.bases
                for shape in reading.shapes(written)
                if isinstance(shape, InstanceShape)
            ]
            self.arguments[asked] = next(
                (one.arguments for one in bases if one.class_place == base),
                next(
                    (
                        given
                        for one in bases
                        if one.class_place in self.classes.entries
                        and (
                            given := self.arguments_given(
                                self.classes.entries[one.class_place], base
                            )
                        )
                    ),
                    (),
                ),
            )
        return self.arguments[asked]

    def may_share(self, one: Shape, other: Shape) -> bool:
        """
        :param one: What something may be.
        :param other: What something may be.
        :return: Whether one object may be both.
        """
        if not isinstance(one, InstanceShape) or not isinstance(other, InstanceShape):
            return True
        first, second = one.class_place, other.class_place
        if {first.qualified_name, second.qualified_name} <= NUMBERS:
            return True
        if (
            self.classes.recognizes(first, second) is not False
            or self.classes.recognizes(second, first) is not False
        ):
            return True
        common = {entry.place for entry in self.classes.subclasses.get(first, ())}
        return any(
            entry.place in common for entry in self.classes.subclasses.get(second, ())
        )
