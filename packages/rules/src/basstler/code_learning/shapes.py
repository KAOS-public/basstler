"""
What code says, without how it is laid out: syntax trees that are equal where the code
means the same, and the code built from them again.
"""

from __future__ import annotations

import builtins
import dataclasses
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from operator import attrgetter

import libcst

from basstler.code_modification.syntax import CallSyntax, ExpressionSyntax

BUILTIN_NAMES = frozenset(vars(builtins))
"""
The names every module can use without binding them.
"""

LAYOUT_NODES = (
    libcst.BaseParenthesizableWhitespace,
    libcst.TrailingWhitespace,
    libcst.EmptyLine,
    libcst.Newline,
    libcst.Comma,
    libcst.Semicolon,
    libcst.Colon,
    libcst.Dot,
    libcst.AssignEqual,
    libcst.LeftParen,
    libcst.RightParen,
    libcst.LeftSquareBracket,
    libcst.RightSquareBracket,
    libcst.LeftCurlyBrace,
    libcst.RightCurlyBrace,
    libcst.ParamSlash,
    libcst.BitOr,
)
"""
The nodes that say how code is laid out rather than what it does; an operator of the
last kind keeps its meaning through the node holding it.
"""

PARENTHESES_FIELDS = frozenset({"lpar", "rpar"})
"""
The fields holding the parentheses around an expression.
"""

SHOWS_ITS_SOURCE = "shows_its_source"
"""
What a field of a formatted string holds besides the fields of its node: whether it
writes the expression before its value, as ``{name=}`` does.
"""


class NodeField(StrEnum):
    """
    The fields of syntax nodes that need reading of their own.
    """

    ANNOTATION = "annotation"
    """
    The type of a parameter, a variable or a result.
    """

    ATTRIBUTE_NAME = "attr"
    """
    The name read of a value.
    """

    CALLED = "func"
    """
    What a call calls.
    """

    BOUND_NAME = "name"
    """
    The name a function, a class or a parameter is bound to.
    """

    ALIAS = "asname"
    """
    The name something is bound to by ``as``.
    """

    KEYWORD = "keyword"
    """
    The name an argument is passed by.
    """

    VALUE = "value"
    """
    The value a node holds.
    """

    ARGUMENTS = "args"
    """
    The arguments of a call.
    """

    ELEMENTS = "elements"
    """
    The elements of a list, a tuple or a set.
    """

    OPERATOR = "operator"
    """
    The operator of an operation.
    """

    QUOTE_START = "start"
    """
    The prefix and quote a formatted string starts with.
    """

    QUOTE_END = "end"
    """
    The quote a formatted string ends with.
    """


type FieldContent = str | bool | None | SyntaxShape | tuple[SyntaxShape, ...]
"""
What a field of a shape holds: a text, a flag, nothing, one shape or several.
"""


@dataclass(frozen=True, kw_only=True)
class Substitution:
    """
    Shapes that stand for other nodes while code is built.
    """

    nodes: Mapping[str, tuple[libcst.CSTNode, ...]] = field(default_factory=dict)
    """
    The nodes put in the place of each name.
    """


@dataclass(frozen=True)
class SyntaxShape:
    """
    One node of a syntax tree by its kind and its content; two are equal where the code
    is, however it is laid out.
    """

    kind: type[libcst.CSTNode]
    """
    The class of the node.
    """

    content: tuple[tuple[str, FieldContent], ...]
    """
    Each field of the node that says something, with what it holds.
    """

    node: libcst.CSTNode = field(compare=False, repr=False)
    """
    The node itself.
    """

    # %% reading a syntax tree

    @classmethod
    def from_node(cls, *, node: libcst.CSTNode) -> SyntaxShape:
        """
        :return: The shape of *node* and everything below it.
        """
        return cls(kind=type(node), content=tuple(cls.content_of(node=node)), node=node)

    @classmethod
    def content_of(cls, *, node: libcst.CSTNode) -> Iterator[tuple[str, FieldContent]]:
        """
        :return: The fields of *node* that say something, with what each holds.
        """
        if isinstance(node, libcst.SimpleString):
            yield NodeField.VALUE, repr(node.evaluated_value)
            return
        if isinstance(node, libcst.FormattedStringExpression):
            yield SHOWS_ITS_SOURCE, node.equal is not None
        for node_field in dataclasses.fields(node):
            if node_field.name in PARENTHESES_FIELDS:
                continue
            value = attrgetter(node_field.name)(node)
            if isinstance(node, libcst.FormattedString) and node_field.name in (
                NodeField.QUOTE_START,
                NodeField.QUOTE_END,
            ):
                continue
            if (
                isinstance(value, libcst.BitOr)
                and node_field.name == NodeField.OPERATOR
            ):
                yield node_field.name, "|"
                continue
            if isinstance(value, (*LAYOUT_NODES, libcst.MaybeSentinel)):
                continue
            if isinstance(value, libcst.CSTNode):
                yield node_field.name, cls.from_node(node=value)
                continue
            if isinstance(value, (list, tuple)):
                yield (
                    node_field.name,
                    tuple(
                        cls.from_node(node=item)
                        for item in value
                        if not isinstance(item, LAYOUT_NODES)
                    ),
                )
                continue
            yield node_field.name, value

    # %% looking into it

    @cached_property
    def fields(self) -> Mapping[str, FieldContent]:
        """
        What each field holds, by its name.
        """
        return dict(self.content)

    @cached_property
    def children(self) -> tuple[tuple[str, SyntaxShape], ...]:
        """
        Every shape directly below this one, with the name of the field holding it.
        """
        return tuple(
            (name, shape)
            for name, content in self.content
            for shape in (content if isinstance(content, tuple) else (content,))
            if isinstance(shape, SyntaxShape)
        )

    def descendants(self) -> Iterator[SyntaxShape]:
        """
        :return: This shape and every one below it, each before those it holds.
        """
        yield self
        for _, child in self.children:
            yield from child.descendants()

    def values_and_statements(self) -> Iterator[SyntaxShape]:
        """
        :return: Every expression that stands for itself and every statement of one line
            in the shape: no name that is only read of a value, bound or imported.
        """
        if self.is_expression or self.is_statement:
            yield self
        for field_name, child in self.children:
            if field_name not in (
                NodeField.ATTRIBUTE_NAME,
                NodeField.KEYWORD,
                NodeField.BOUND_NAME,
                NodeField.ALIAS,
            ) and not issubclass(child.kind, libcst.Import | libcst.ImportFrom):
                yield from child.values_and_statements()

    @cached_property
    def size(self) -> int:
        """
        How many nodes the shape has.
        """
        return 1 + sum(child.size for _, child in self.children)

    @cached_property
    def is_expression(self) -> bool:
        """
        Whether the shape gives a value; an unpacked item of a list gives several.
        """
        return (
            issubclass(self.kind, libcst.BaseExpression)
            and self.kind is not libcst.StarredElement
        )

    @cached_property
    def is_statement(self) -> bool:
        """
        Whether the shape is a statement of one line that imports nothing.
        """
        return issubclass(self.kind, libcst.BaseSmallStatement) and not issubclass(
            self.kind, libcst.Import | libcst.ImportFrom
        )

    @cached_property
    def name(self) -> str | None:
        """
        The name, when the shape is one.
        """
        if self.kind is not libcst.Name:
            return None
        return self.fields[NodeField.VALUE]

    @cached_property
    def dotted_name(self) -> tuple[str, ...] | None:
        """
        The parts of the name, when the shape is a name or an attribute of one.
        """
        if self.kind is libcst.Name:
            return (self.name,)
        if self.kind is not libcst.Attribute:
            return None
        start = self.fields[NodeField.VALUE].dotted_name
        if start is None:
            return None
        return (*start, self.fields[NodeField.ATTRIBUTE_NAME].name)

    @cached_property
    def read_names(self) -> frozenset[str]:
        """
        The names the code reads: neither those read of a value nor keywords.
        """
        if self.name is not None:
            return frozenset({self.name})
        return frozenset(
            name
            for field_name, child in self.children
            if field_name not in (NodeField.ATTRIBUTE_NAME, NodeField.KEYWORD)
            for name in child.read_names
        )

    # %% changing it

    def with_content(self, *, content: Mapping[str, FieldContent]) -> SyntaxShape:
        """
        :param content: What some fields hold instead.
        :return: The shape with those fields changed.
        """
        return dataclasses.replace(
            self,
            content=tuple(
                (name, content.get(name, original)) for name, original in self.content
            ),
        )

    def with_replaced(
        self, *, replacements: Mapping[int, SyntaxShape | None]
    ) -> SyntaxShape:
        """
        :param replacements: The shapes put in the place of others, by the identity of
            the shape they replace; ``None`` leaves an item of a sequence out.
        :return: The shape with each of them replaced, itself where it holds none.
        """
        if id(self) in replacements:
            return replacements[id(self)]
        changed: dict[str, FieldContent] = {}
        for name, content in self.content:
            if isinstance(content, SyntaxShape):
                new = content.with_replaced(replacements=replacements)
                if new is not content:
                    changed[name] = new
            if isinstance(content, tuple):
                items = tuple(
                    item
                    for item in (
                        old.with_replaced(replacements=replacements) for old in content
                    )
                    if item is not None
                )
                if len(items) != len(content) or any(
                    new is not old for new, old in zip(items, content, strict=True)
                ):
                    changed[name] = items
        return self.with_content(content=changed) if changed else self

    # %% building code from it

    def built(self, *, substitution: Substitution) -> libcst.CSTNode:
        """
        :param substitution: The nodes standing for some names of the shape.
        :return: The code of the shape, laid out as its own node where nothing in it was
            changed or substituted, and plainly elsewhere.
        """
        if self.name in substitution.nodes:
            (node,) = substitution.nodes[self.name]
            return node
        if self.content == SyntaxShape.from_node(node=self.node).content and not any(
            shape.name in substitution.nodes for shape in self.descendants()
        ):
            return self.node
        arguments = {
            name: self.built_content(name=name, substitution=substitution)
            if isinstance(content, (SyntaxShape, tuple))
            else attrgetter(name)(self.node)
            for name, content in self.content
            if name != SHOWS_ITS_SOURCE
        }
        if isinstance(self.node, libcst.FormattedString):
            arguments[NodeField.QUOTE_START] = self.node.start
            arguments[NodeField.QUOTE_END] = self.node.end
        if isinstance(self.node, libcst.Arg) and self.node.keyword is not None:
            arguments["equal"] = CallSyntax.keyword_argument(
                keyword=self.node.keyword.value, value=self.node.value
            ).equal
        return self.kind(**arguments)

    def built_content(
        self, *, name: str, substitution: Substitution
    ) -> libcst.CSTNode | list[libcst.CSTNode]:
        """
        :param name: A field holding a shape or several.
        :return: The code of what it holds, in parentheses where the field needs them.
        """
        content = self.fields[name]
        if isinstance(content, tuple):
            return [
                node
                for item in content
                for node in item.built_items(substitution=substitution)
            ]
        node = content.built(substitution=substitution)
        if not isinstance(node, libcst.BaseExpression):
            return node
        if isinstance(node, libcst.GeneratorExp):
            return ExpressionSyntax(expression=node).operand
        if self.kind in (libcst.Arg, libcst.Element, libcst.StarredElement):
            return ExpressionSyntax(expression=node).argument
        if issubclass(
            self.kind,
            libcst.Attribute
            | libcst.Call
            | libcst.Subscript
            | libcst.BinaryOperation
            | libcst.BooleanOperation
            | libcst.UnaryOperation
            | libcst.Comparison
            | libcst.ComparisonTarget
            | libcst.Await,
        ):
            return ExpressionSyntax(expression=node).operand
        return node

    def built_items(self, *, substitution: Substitution) -> list[libcst.CSTNode]:
        """
        :return: The code of the shape as an item of a sequence: several items where it
            is an unpacked name that stands for several.
        """
        value = self.fields.get(NodeField.VALUE)
        if (
            isinstance(value, SyntaxShape)
            and value.name in substitution.nodes
            and (
                self.kind is libcst.StarredElement
                or self.fields.get("star") in ("*", "**")
            )
        ):
            return [
                self.item_of_own_kind(item=item)
                for item in substitution.nodes[value.name]
            ]
        return [self.built(substitution=substitution)]

    def item_of_own_kind(self, *, item: libcst.CSTNode) -> libcst.CSTNode:
        """
        :param item: An argument, an element of a list or a tuple, or what this shape
            unpacks.
        :return: The same value as an argument where this shape is one, and as an element
            where it is an element.
        """
        if isinstance(item, libcst.BaseExpression) and not isinstance(
            item, libcst.StarredElement
        ):
            if self.kind is libcst.Arg:
                return libcst.Arg(value=item, star=self.node.star)
            return libcst.StarredElement(value=item)
        if self.kind is libcst.Arg:
            if isinstance(item, libcst.Arg):
                return item.with_changes(comma=libcst.MaybeSentinel.DEFAULT)
            star = "*" if isinstance(item, libcst.StarredElement) else ""
            return libcst.Arg(value=item.value, star=star)
        if isinstance(item, libcst.Arg):
            element = libcst.StarredElement if item.star else libcst.Element
            return element(value=item.value)
        return item.with_changes(comma=libcst.MaybeSentinel.DEFAULT)

    @property
    def outline(self) -> str:
        """
        The code of the shape on one line, with ``_`` for every name that is not
        built in and every text.
        """
        blank = SyntaxShape.from_node(node=libcst.Name("_"))
        text = SyntaxShape.from_node(node=libcst.SimpleString('"_"'))
        kept = self.with_replaced(
            replacements={
                id(shape): blank if shape.name is not None else text
                for shape in self.values_and_statements()
                if shape.kind in (libcst.SimpleString, libcst.ConcatenatedString)
                or (shape.name is not None and shape.name not in BUILTIN_NAMES)
            }
        )
        return " ".join(kept.source.split())

    @property
    def source(self) -> str:
        """
        The code of the shape, an expression over several lines in parentheses.
        """
        code = libcst.Module([]).code_for_node(self.built(substitution=Substitution()))
        return f"({code})" if self.is_expression and "\n" in code else code
