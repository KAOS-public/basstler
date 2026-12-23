"""
What a value may be by the annotation the source gives it.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass, replace

from basstler.code_catalogue.effects.certainty import OpenReason
from basstler.code_catalogue.effects.class_table import ClassTable
from basstler.code_catalogue.effects.library import UNKNOWN_SHAPES
from basstler.code_catalogue.effects.values import (
    ClassShape,
    InstanceShape,
    Shape,
    Shapes,
    UnknownShape,
)
from basstler.code_catalogue.python_source import ParsedSource
from basstler.code_catalogue.reader import DefinitionReader
from basstler.code_catalogue.references import DefinitionPlace
from basstler.code_catalogue.resolution import NameTarget
from basstler.code_catalogue.scopes import NameUse, ReadingContext

NONE_TYPE = InstanceShape(DefinitionPlace("builtins.NoneType"))
"""
What ``None`` is.
"""

TEXT = InstanceShape(DefinitionPlace("builtins.str"))
"""
What a text is.
"""

TRANSPARENT_FORMS = frozenset(
    (
        "typing.Annotated",
        "typing.ClassVar",
        "typing.Final",
        "typing.NotRequired",
        "typing.Optional",
        "typing.ReadOnly",
        "typing.Required",
        "typing.Union",
    )
)
"""
The special forms whose value is of the types they list, the first alone for
``Annotated``.
"""

CLASS_FORMS = frozenset(("builtins.type", "typing.Type"))
"""
The names annotating a class itself.
"""


@dataclass(frozen=True)
class TypeReading:
    """
    Reads the annotations of one place in a file.
    """

    reader: DefinitionReader
    """
    What reads the names of the file.
    """

    context: ReadingContext
    """
    The place.
    """

    classes: ClassTable
    """
    The classes an annotation can name.
    """

    receiver: DefinitionPlace | None = None
    """
    The class ``Self`` stands for.
    """

    def shapes(self, annotation: ast.expr) -> Shapes:
        """
        :param annotation: An annotation.
        :return: What a value so annotated may be.
        """
        deferred = replace(
            self.context,
            use=NameUse.DEFERRED
            if self.reader.module.source.keeps_annotations_as_text
            else NameUse.ANNOTATION,
        )
        return frozenset(replace(self, context=deferred).shapes_in(annotation))

    def shapes_in(self, annotation: ast.expr) -> Iterator[Shape]:
        """
        :param annotation: An annotation or a part of one.
        :return: Each thing a value so annotated may be.
        """
        if isinstance(annotation, ast.Constant):
            yield from self.shapes_of_constant(annotation)
        elif isinstance(annotation, ast.BinOp):
            yield from self.shapes_in(annotation.left)
            yield from self.shapes_in(annotation.right)
        elif isinstance(annotation, ast.Subscript):
            yield from self.shapes_of_subscript(annotation)
        else:
            yield from self.shapes_named(annotation, ())

    def shapes_of_constant(self, annotation: ast.Constant) -> Iterator[Shape]:
        """
        :param annotation: ``None``, or an annotation written as a string.
        :return: As :meth:`shapes_in`.
        """
        if annotation.value is None:
            yield NONE_TYPE
            return
        written = (
            ParsedSource(annotation.value.strip()).expression
            if isinstance(annotation.value, str)
            else None
        )
        if written is None:
            yield from UNKNOWN_SHAPES
            return
        yield from self.shapes_in(written)

    def named(self, expression: ast.expr) -> NameTarget | None:
        """
        :param expression: A name in an annotation.
        :return: What it names in the end, ``None`` when that is unknown.
        """
        meaning = self.reader.meaning(expression, self.context)
        if not isinstance(meaning, NameTarget):
            return None
        is_text = DefinitionPlace(meaning.qualified_name, meaning.file) == (
            TEXT.class_place
        )
        return None if is_text and self.is_of_commit(expression) else meaning

    def is_of_commit(self, expression: ast.expr) -> bool:
        """
        :param expression: A name in an annotation.
        :return: Whether the commit defines it, so that one meaning text may be the
            alias of a type written in quotes.
        """
        path = ParsedSource.dotted_path(self.reader.without_arguments(expression))
        named = path and self.reader.resolver.referred_to(
            path, self.context.scopes, self.context.reading_at(expression)
        )
        return isinstance(named, NameTarget) and named.file is not None

    def shapes_of_subscript(self, annotation: ast.Subscript) -> Iterator[Shape]:
        """
        :param annotation: A type with arguments.
        :return: As :meth:`shapes_in`.
        """
        written = annotation.slice
        arguments = written.elts if isinstance(written, ast.Tuple) else [written]
        named = self.named(annotation)
        path = named and named.file is None and named.qualified_name
        path = path and path.replace("typing_extensions.", "typing.")
        if path == "typing.Literal":
            for argument in arguments:
                yield from self.literal_shapes(argument)
            return
        if path in TRANSPARENT_FORMS:
            for argument in arguments[:1] if path == "typing.Annotated" else arguments:
                yield from self.shapes_in(argument)
            if path == "typing.Optional":
                yield NONE_TYPE
            return
        if path in CLASS_FORMS:
            for shape in self.shapes_in(arguments[0]):
                yield (
                    ClassShape(shape.class_place, is_exact=False)
                    if isinstance(shape, InstanceShape)
                    else shape
                )
            return
        yield from self.shapes_named(
            annotation.value,
            tuple(
                frozenset(self.shapes_in(argument))
                for argument in arguments
                if not (
                    isinstance(argument, ast.List)
                    or (isinstance(argument, ast.Constant) and argument.value is ...)
                )
            ),
        )

    def literal_shapes(self, argument: ast.expr) -> Iterator[Shape]:
        """
        :param argument: A value ``Literal`` lists.
        :return: What it is.
        """
        if isinstance(argument, ast.Constant):
            yield InstanceShape(
                DefinitionPlace(f"builtins.{type(argument.value).__name__}")
            )
        elif isinstance(argument, ast.Attribute):
            yield from self.shapes_named(argument.value, ())
        else:
            yield from UNKNOWN_SHAPES

    def shapes_named(
        self, expression: ast.expr, arguments: tuple[Shapes, ...]
    ) -> Iterator[Shape]:
        """
        :param expression: The name of a type.
        :param arguments: What an instance of it is annotated to hold.
        :return: As :meth:`shapes_in`.
        """
        named = self.named(expression)
        if named is None:
            yield from UNKNOWN_SHAPES
            return
        place = DefinitionPlace(named.qualified_name, named.file)
        if place in self.classes.entries:
            yield InstanceShape(place, arguments, is_exact=False)
            return
        if named.file is not None:
            yield from self.shapes_of_bound(expression)
            return
        path = self.classes.library.canonical(named.qualified_name)
        if path == "typing.Self" and self.receiver is not None:
            yield InstanceShape(self.receiver, is_exact=False)
        elif path in ("typing.Any", "builtins.object") or path.startswith("typing."):
            yield (
                InstanceShape(DefinitionPlace(path), is_exact=False)
                if path in self.classes.library.classes and path != "builtins.object"
                else UnknownShape(OpenReason.UNKNOWN_CLASS)
            )
        elif path in CLASS_FORMS or path == "types.UnionType":
            yield from UNKNOWN_SHAPES
        elif path in ("builtins.None", "types.NoneType"):
            yield NONE_TYPE
        else:
            yield InstanceShape(DefinitionPlace(path), arguments, is_exact=False)

    def shapes_of_bound(self, expression: ast.expr) -> Iterator[Shape]:
        """
        :param expression: A name of the commit that is no class it defines once.
        :return: What the bound of a type parameter allows, nothing known for others.
        """
        if isinstance(expression, ast.Name):
            for scope_owner in self.type_parameter_owners():
                for parameter in scope_owner.type_params:
                    if (
                        parameter.name == expression.id
                        and isinstance(parameter, ast.TypeVar)
                        and parameter.bound is not None
                    ):
                        yield from self.shapes_in(parameter.bound)
                        return
        yield from UNKNOWN_SHAPES

    def type_parameter_owners(self) -> Iterator[ast.ClassDef]:
        """
        :return: The class whose type parameters the place sees, if any.
        """
        if self.receiver in self.classes.entries:
            yield self.classes.entries[self.receiver].code.node
