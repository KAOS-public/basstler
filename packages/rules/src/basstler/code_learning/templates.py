"""
Code with holes in it: whether other code has its shape, and what stands in each hole.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from functools import cached_property
from types import MappingProxyType

import libcst

from basstler.code_learning.module_names import ImportedName, ModuleNames
from basstler.code_learning.shapes import NodeField, SyntaxShape

OTHER_KEYWORDS_HOLE = "OTHERS"
"""
The hole standing for every keyword argument a template does not name, written
``**OTHERS``.
"""

# %% what stands in the holes


@dataclass(frozen=True, kw_only=True)
class Binding:
    """
    What stands in each hole of a template.
    """

    values: Mapping[str, tuple[SyntaxShape, ...]] = field(
        default_factory=lambda: MappingProxyType({})
    )
    """
    The shape in each hole by its name; the arguments or elements in one standing for
    any number of them.
    """

    def bound(self, *, hole: str, values: tuple[SyntaxShape, ...]) -> Binding | None:
        """
        :return: The binding with *values* in *hole*; ``None`` where other values stand
            in it already.
        """
        if hole not in self.values:
            return Binding(values=MappingProxyType({**self.values, hole: values}))
        return self if self.values[hole] == values else None


# %% arguments


@dataclass(frozen=True, kw_only=True)
class ArgumentList:
    """
    The arguments of a call, apart by how they are passed.
    """

    arguments: tuple[SyntaxShape, ...]
    """
    The arguments, in order.
    """

    @cached_property
    def positional(self) -> tuple[SyntaxShape, ...]:
        """
        The arguments passed by position, unpacked ones included.
        """
        return tuple(
            argument
            for argument in self.arguments
            if argument.fields[NodeField.KEYWORD] is None
            and argument.fields["star"] != "**"
        )

    @cached_property
    def by_keyword(self) -> Mapping[str, SyntaxShape]:
        """
        The arguments passed by keyword.
        """
        return {
            argument.fields[NodeField.KEYWORD].name: argument
            for argument in self.arguments
            if argument.fields[NodeField.KEYWORD] is not None
        }

    @cached_property
    def unpacked_keywords(self) -> tuple[SyntaxShape, ...]:
        """
        The arguments unpacking a mapping.
        """
        return tuple(
            argument for argument in self.arguments if argument.fields["star"] == "**"
        )


# %% templates


@dataclass(frozen=True, kw_only=True)
class Template:
    """
    Code in which some names are holes.
    """

    shape: SyntaxShape
    """
    The code.
    """

    holes: frozenset[str]
    """
    The names in it that stand for other code.
    """

    imported: Mapping[str, ImportedName]
    """
    What the other names mean that an import has to bind, by name.
    """

    @classmethod
    def from_source(
        cls, *, source: str, holes: Iterable[str], imported: Iterable[ImportedName]
    ) -> Template:
        """
        :param source: An expression or a statement of one line.
        :return: The template of that code.
        """
        (statement,) = libcst.ensure_type(
            libcst.parse_statement(source), libcst.SimpleStatementLine
        ).body
        node = statement.value if isinstance(statement, libcst.Expr) else statement
        return cls(
            shape=SyntaxShape.from_node(node=node),
            holes=frozenset(holes),
            imported={name.bound_name: name for name in imported},
        )

    # %% what is fixed in it

    def is_repeated_hole(self, *, item: SyntaxShape) -> bool:
        """
        :param item: An argument or element of the template.
        :return: Whether it stands for any number of them.
        """
        value = item.fields.get(NodeField.VALUE)
        starred = item.kind is libcst.StarredElement or item.fields.get("star") == "*"
        return starred and isinstance(value, SyntaxShape) and value.name in self.holes

    @cached_property
    def has_other_keywords(self) -> bool:
        """
        Whether the template is a call that may pass any further keyword argument.
        """
        return self.shape.kind is libcst.Call and any(
            argument.fields["star"] == "**"
            and argument.fields[NodeField.VALUE].name == OTHER_KEYWORDS_HOLE
            for argument in self.shape.fields[NodeField.ARGUMENTS]
        )

    @cached_property
    def fixed_names(self) -> frozenset[str]:
        """
        Every name written in the template that is no hole.
        """
        return frozenset(
            shape.name
            for shape in self.shape.descendants()
            if shape.name is not None and shape.name not in self.holes
        )

    @cached_property
    def fixed_size(self) -> int:
        """
        How many names and literals the template fixes: the higher, the fewer places it
        can match.
        """
        literals = sum(
            1
            for shape in self.shape.descendants()
            if shape.kind
            in (
                libcst.SimpleString,
                libcst.Integer,
                libcst.Float,
                libcst.FormattedStringText,
            )
        )
        names = sum(
            1
            for shape in self.shape.descendants()
            if shape.name is not None and shape.name not in self.holes
        )
        return literals + names

    @cached_property
    def words(self) -> frozenset[str]:
        """
        The words a file must hold to hold a match: the names an import cannot rename.
        """
        renamable = set(self.imported)
        return frozenset(name for name in self.fixed_names if name not in renamable)

    # %% matching

    def match(self, *, shape: SyntaxShape, names: ModuleNames) -> Binding | None:
        """
        :param shape: Code of a module.
        :param names: The names of that module.
        :return: What stands in the holes, where *shape* is the template with its holes
            filled; ``None`` where it is not.
        """
        return self.match_shape(
            template=self.shape, shape=shape, names=names, binding=Binding()
        )

    def match_shape(
        self,
        *,
        template: SyntaxShape,
        shape: SyntaxShape,
        names: ModuleNames,
        binding: Binding,
    ) -> Binding | None:
        """
        :param template: A part of the template.
        :param binding: What the holes matched so far hold.
        :return: *binding* with the holes of *template* filled, ``None`` where *shape*
            does not fit.
        """
        if template.name in self.holes:
            return binding.bound(hole=template.name, values=(shape,))
        dotted = template.dotted_name
        if dotted is not None and dotted[0] not in self.holes:
            return (
                binding
                if self.means_the_same(dotted=dotted, shape=shape, names=names)
                else None
            )
        if template.kind is not shape.kind:
            return None
        for name, expected in template.content:
            if name in (NodeField.ATTRIBUTE_NAME, NodeField.KEYWORD):
                if expected != shape.fields[name]:
                    return None
                continue
            matched = self.match_content(
                expected=expected,
                actual=shape.fields.get(name),
                names=names,
                binding=binding,
            )
            if matched is None:
                return None
            binding = matched
        return binding

    def match_content(
        self,
        *,
        expected: object,
        actual: object,
        names: ModuleNames,
        binding: Binding,
    ) -> Binding | None:
        """
        :param expected: What a field of the template holds.
        :param actual: What the same field of the code holds.
        :return: As :meth:`match_shape`.
        """
        if isinstance(expected, SyntaxShape):
            if not isinstance(actual, SyntaxShape):
                return None
            return self.match_shape(
                template=expected, shape=actual, names=names, binding=binding
            )
        if not isinstance(expected, tuple):
            return binding if expected == actual else None
        if not isinstance(actual, tuple):
            return None
        if any(item.kind is libcst.Arg for item in expected):
            return self.match_arguments(
                expected=ArgumentList(arguments=expected),
                actual=ArgumentList(arguments=actual),
                names=names,
                binding=binding,
            )
        return self.match_items(
            expected=expected, actual=actual, names=names, binding=binding
        )

    def match_items(
        self,
        *,
        expected: tuple[SyntaxShape, ...],
        actual: tuple[SyntaxShape, ...],
        names: ModuleNames,
        binding: Binding,
    ) -> Binding | None:
        """
        :param expected: Items of the template, the last one perhaps standing for any
            number.
        :param actual: Items of the code.
        :return: As :meth:`match_shape`.
        """
        repeated = bool(expected) and self.is_repeated_hole(item=expected[-1])
        single = expected[:-1] if repeated else expected
        if len(actual) < len(single) or (len(actual) != len(single) and not repeated):
            return None
        for template_item, item in zip(single, actual, strict=False):
            matched = self.match_shape(
                template=template_item, shape=item, names=names, binding=binding
            )
            if matched is None:
                return None
            binding = matched
        if not repeated:
            return binding
        return binding.bound(
            hole=expected[-1].fields[NodeField.VALUE].name, values=actual[len(single) :]
        )

    def match_arguments(
        self,
        *,
        expected: ArgumentList,
        actual: ArgumentList,
        names: ModuleNames,
        binding: Binding,
    ) -> Binding | None:
        """
        :param expected: The arguments of a call in the template, whose keyword
            arguments may stand in any order.
        :param actual: The arguments of a call of the code.
        :return: As :meth:`match_shape`.
        """
        matched = self.match_items(
            expected=expected.positional,
            actual=actual.positional,
            names=names,
            binding=binding,
        )
        for keyword, argument in expected.by_keyword.items():
            if matched is None or keyword not in actual.by_keyword:
                return None
            matched = self.match_shape(
                template=argument.fields[NodeField.VALUE],
                shape=actual.by_keyword[keyword].fields[NodeField.VALUE],
                names=names,
                binding=matched,
            )
        if matched is None:
            return None
        others = tuple(
            argument
            for argument in actual.arguments
            if argument in actual.unpacked_keywords
            or (
                argument.fields[NodeField.KEYWORD] is not None
                and argument.fields[NodeField.KEYWORD].name not in expected.by_keyword
            )
        )
        if expected.unpacked_keywords:
            return matched.bound(hole=OTHER_KEYWORDS_HOLE, values=others)
        return None if others else matched

    def means_the_same(
        self, *, dotted: tuple[str, ...], shape: SyntaxShape, names: ModuleNames
    ) -> bool:
        """
        :param dotted: A dotted name the template fixes.
        :return: Whether *shape* refers to the same thing in its own module, whichever
            way that imports it.
        """
        if dotted[0] not in self.imported:
            return shape.dotted_name == dotted and dotted[0] not in names.imported
        expected = ".".join((self.imported[dotted[0]].qualified_name, *dotted[1:]))
        return names.qualified(shape=shape) == expected

    def with_shape(self, *, shape: SyntaxShape) -> Template:
        """
        :return: The template of *shape* with the same holes and imports.
        """
        return replace(self, shape=shape)
