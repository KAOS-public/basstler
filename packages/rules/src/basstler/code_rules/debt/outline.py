"""
The definitions of a Python source and what each says, apart from its layout and place.
"""

from __future__ import annotations

import ast
import hashlib
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from functools import cached_property

DEFINITION_NODES = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
"""
The kinds of syntax tree nodes that define a name with a body.
"""

# %% what code says


@dataclass(frozen=True, kw_only=True)
class CodeMeaning:
    """
    What a piece of code says: its words without layout, comments and the name it is
    defined by.
    """

    words: tuple[str, ...]
    """
    The syntax tree in reading order: each node's kind and the values it holds.
    """

    @classmethod
    def from_text(cls, *, text: str) -> CodeMeaning:
        """
        :param text: Text that is no code, such as a comment.
        """
        return cls(words=tuple(text.split()))

    @classmethod
    def from_node(cls, *, node: ast.AST, with_definitions: bool = True) -> CodeMeaning:
        """
        :param node: A statement or a module.
        :param with_definitions: Whether the functions and classes in its body count.
        """
        return cls(
            words=tuple(cls.words_of_node(node=node, with_definitions=with_definitions))
        )

    @classmethod
    def words_of_node(cls, *, node: ast.AST, with_definitions: bool) -> Iterator[str]:
        """
        :return: The words of the node, its own name left out when it is a definition.
        """
        yield type(node).__name__
        for field_name, value in ast.iter_fields(node):
            if field_name == "name" and isinstance(node, DEFINITION_NODES):
                continue
            for item in value if isinstance(value, list) else [value]:
                yield from cls.words_of_value(
                    value=item, with_definitions=with_definitions
                )

    @classmethod
    def words_of_value(cls, *, value: object, with_definitions: bool) -> Iterator[str]:
        """
        :param value: What a field of a node holds.
        :return: Its words; whitespace in a text counts as one space, since a docstring's
            differs with its indentation.
        """
        if isinstance(value, ast.expr_context) or value is None:
            return
        if isinstance(value, ast.AST):
            if with_definitions or not isinstance(value, DEFINITION_NODES):
                yield from cls.words_of_node(node=value, with_definitions=True)
            return
        yield " ".join(value.split()) if isinstance(value, str) else repr(value)

    @cached_property
    def digest(self) -> str:
        """
        A text equal for two pieces of code exactly when their words are.
        """
        return hashlib.sha256("\0".join(self.words).encode()).hexdigest()

    @cached_property
    def word_runs(self) -> Counter[tuple[str, ...]]:
        """
        How often each three words follow one another.
        """
        return Counter(zip(self.words, self.words[1:], self.words[2:], strict=False))

    def similarity_to(self, other: CodeMeaning) -> float:
        """
        :return: The share of both pieces' :attr:`word_runs` the two have in common, from
            0 to 1.
        """
        total = self.word_runs.total() + other.word_runs.total()
        if not total:
            return 0.0
        return 2 * (self.word_runs & other.word_runs).total() / total


# %% definitions


@dataclass(frozen=True, kw_only=True)
class OutlinedDefinition:
    """
    A function or class of a source.
    """

    node: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef
    """
    Its syntax tree.
    """

    qualified_name: str
    """
    Its name behind those of the definitions around it, joined by dots.
    """

    @property
    def first_line(self) -> int:
        """
        The line it starts on, its decorators included.
        """
        return min(
            [self.node.lineno]
            + [decorator.lineno for decorator in self.node.decorator_list]
        )

    @property
    def last_line(self) -> int:
        """
        The line it ends on.
        """
        return self.node.end_lineno or self.node.lineno

    @cached_property
    def own_meaning(self) -> CodeMeaning:
        """
        What it says itself: a class without its methods and nested classes, a function
        with everything in it.
        """
        return CodeMeaning.from_node(
            node=self.node, with_definitions=not isinstance(self.node, ast.ClassDef)
        )


@dataclass(frozen=True, kw_only=True)
class SourceOutline:
    """
    The definitions and statements of one Python source, found by line.
    """

    source: str
    """
    The text of the source, which is valid Python.
    """

    @cached_property
    def module(self) -> ast.Module:
        """
        The source's syntax tree.
        """
        return ast.parse(self.source)

    @cached_property
    def definitions(self) -> tuple[OutlinedDefinition, ...]:
        """
        Every function and class, each before the ones in it.
        """
        return tuple(self.definitions_in(body=self.module.body, prefix=""))

    @classmethod
    def definitions_in(
        cls, *, body: Sequence[ast.AST], prefix: str
    ) -> Iterator[OutlinedDefinition]:
        """
        :param body: Nodes to look through.
        :param prefix: The qualified name of the definition around them, with a dot.
        :return: The definitions among and below them.
        """
        for node in body:
            if not isinstance(node, DEFINITION_NODES):
                yield from cls.definitions_in(
                    body=list(ast.iter_child_nodes(node)), prefix=prefix
                )
                continue
            name = f"{prefix}{node.name}"
            yield OutlinedDefinition(node=node, qualified_name=name)
            yield from cls.definitions_in(body=node.body, prefix=f"{name}.")

    def definition_around(self, *, line: int) -> OutlinedDefinition | None:
        """
        :param line: A line number, counting from one.
        :return: The innermost definition holding the line, none outside of all.
        """
        around = [
            definition
            for definition in self.definitions
            if definition.first_line <= line <= definition.last_line
        ]
        return around[-1] if around else None

    def meaning_at(self, *, first_line: int, last_line: int) -> CodeMeaning:
        """
        :return: What the smallest statement holding the lines says, or the lines
            themselves when they hold only comments.
        """
        lines = self.source.splitlines()[first_line - 1 : last_line]
        if all(line.strip().startswith("#") for line in lines):
            return CodeMeaning.from_text(text="\n".join(lines))
        around = [
            node
            for node in ast.walk(self.module)
            if isinstance(node, ast.stmt)
            and self.first_line_of(statement=node) <= first_line
            and last_line <= (node.end_lineno or node.lineno)
        ]
        # ast.walk goes level by level, so the last one is the deepest.
        return CodeMeaning.from_node(node=around[-1] if around else self.module)

    @staticmethod
    def first_line_of(*, statement: ast.stmt) -> int:
        """
        :return: The line the statement starts on, its decorators included.
        """
        if not isinstance(statement, DEFINITION_NODES):
            return statement.lineno
        return min(
            [statement.lineno]
            + [decorator.lineno for decorator in statement.decorator_list]
        )
