"""
What a Python file holds, read from its text alone: its syntax tree and the names its
imports bind.
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Iterator
from contextlib import ContextDecorator
from dataclasses import dataclass, field
from functools import cached_property

from basstler.json_model import ValidatedJSONModel

FUTURE_MODULE = "__future__"
"""
The module whose imports change how the rest of the file is compiled.
"""

ANNOTATIONS_FEATURE = "annotations"
"""
What a file imports from :data:`FUTURE_MODULE` to keep its annotations as text.
"""

# %% Python's own limits


@dataclass
class LiftedLimits(ContextDecorator):
    """
    Lets Python follow code nested as deep, and write numbers as long, as a file it can
    parse holds.
    """

    recursion_limit: int = 200_000
    """
    How many calls may wait for one another, some thirty for each level the parser
    allows.
    """

    unlimited_digits: int = 0
    """
    What Python takes for no limit on the digits of a number it writes.
    """

    recursion_limit_before: int = field(init=False)
    """
    What Python limited waiting calls to before.
    """

    digit_limit_before: int = field(init=False)
    """
    What Python limited the digits of a number to before.
    """

    def __enter__(self) -> None:
        """
        Lift both limits.
        """
        self.recursion_limit_before = sys.getrecursionlimit()
        self.digit_limit_before = sys.get_int_max_str_digits()
        sys.setrecursionlimit(max(self.recursion_limit, self.recursion_limit_before))
        sys.set_int_max_str_digits(self.unlimited_digits)

    def __exit__(self, *failure: object) -> None:
        """
        Set both as before, whether or not the work failed.

        :param failure: What the work raised, which is not handled.
        """
        sys.setrecursionlimit(self.recursion_limit_before)
        sys.set_int_max_str_digits(self.digit_limit_before)


# %% one import binding


@dataclass(frozen=True)
class ImportBinding:
    """
    A name an import statement binds, and what it binds it to.
    """

    bound_name: str
    """
    The name the rest of the file refers to.
    """

    source: str
    """
    The dotted path of the module or module member the name is bound to.
    """


@dataclass(frozen=True)
class ImportBindings:
    """
    Every name a file's import statements bind.
    """

    bindings: frozenset[ImportBinding]
    """
    The bindings, wherever in the file their import statement is.
    """

    def sources_of(self, bound_name: str) -> frozenset[str]:
        """
        :param bound_name: A name the imports may bind.
        :return: Everything the imports bind it to.
        """
        return frozenset(
            binding.source
            for binding in self.bindings
            if binding.bound_name == bound_name
        )

    def refers_to(self, expression: ast.expr, module: str, member: str) -> bool:
        """
        :param expression: A name or an attribute in the file.
        :param module: The module defining the member.
        :param member: The member's name in it.
        :return: Whether the expression refers to that member through these bindings.
        """
        if isinstance(expression, ast.Name):
            return self.sources_of(expression.id) == {f"{module}.{member}"}
        return (
            isinstance(expression, ast.Attribute)
            and expression.attr == member
            and isinstance(expression.value, ast.Name)
            and self.sources_of(expression.value.id) == {module}
        )

    def agrees_with(self, other: ImportBindings) -> bool:
        """
        :param other: The bindings of another version of the file.
        :return: Whether every name both bind is bound to the same sources by both.
        """
        bound_names = {binding.bound_name for binding in self.bindings}
        return all(
            self.sources_of(binding.bound_name) == other.sources_of(binding.bound_name)
            for binding in other.bindings
            if binding.bound_name in bound_names
        )


# %% a run of lines


class LineSpan(ValidatedJSONModel):
    """
    Consecutive lines of a file, counted from one, both ends included.
    """

    first: int
    """
    The first line.
    """

    last: int
    """
    The last line.
    """

    @property
    def numbers(self) -> range:
        """
        The number of each of its lines.
        """
        return range(self.first, self.last + 1)


@dataclass(frozen=True, order=True)
class SourcePosition:
    """
    A place in the text of a file, ordered as written.
    """

    line: int
    """
    The line, counted from one.
    """

    column: int
    """
    The bytes of the line before it.
    """

    @classmethod
    def start_of(cls, node: ast.expr) -> SourcePosition:
        """
        :param node: An expression of the file.
        :return: Where it starts.
        """
        return cls(node.lineno, node.col_offset)

    @classmethod
    def end_of(cls, node: ast.stmt) -> SourcePosition:
        """
        :param node: A statement of the file.
        :return: Where it ends.
        """
        return cls(node.end_lineno, node.end_col_offset)


# %% the file


TOO_DEEP_FAILURES = (MemoryError, RecursionError)
"""
What parsing raises on code nested deeper than the parser follows.
"""


@dataclass(frozen=True)
class ParsedSource:
    """
    The text of a Python file, parsed but never imported.
    """

    text: str
    """
    The file's content.
    """

    package: tuple[str, ...] = ()
    """
    The names of the directories holding the file, from the repository's root; empty
    when unknown, which leaves relative imports unresolved.
    """

    @cached_property
    def lines(self) -> tuple[str, ...]:
        """
        The text of each line, as Python counts them.
        """
        return tuple(self.text.replace("\r\n", "\n").replace("\r", "\n").split("\n"))

    @cached_property
    def tree(self) -> ast.Module:
        """
        The file's syntax tree.

        :raises SyntaxError: If the file is not valid Python.
        :raises MemoryError: If it is nested too deeply to parse, as
            :class:`RecursionError`.
        """
        return ast.parse(self.text)

    @cached_property
    def parses(self) -> bool:
        """
        Whether the text is valid Python that Python can parse.
        """
        try:
            return isinstance(self.tree, ast.Module)
        except (SyntaxError, *TOO_DEEP_FAILURES):
            return False

    @cached_property
    def is_too_deeply_nested(self) -> bool:
        """
        Whether Python gives up parsing the text, so it may be valid.
        """
        try:
            return not isinstance(self.tree, ast.Module)
        except SyntaxError:
            return False
        except TOO_DEEP_FAILURES:
            return True

    @cached_property
    def keeps_annotations_as_text(self) -> bool:
        """
        Whether the file imports ``annotations`` from ``__future__``, so none of its
        annotations is evaluated where it stands.
        """
        return any(
            alias.name == ANNOTATIONS_FEATURE
            for statement in self.tree.body
            if isinstance(statement, ast.ImportFrom)
            and statement.module == FUTURE_MODULE
            for alias in statement.names
        )

    @staticmethod
    def dotted_path(expression: ast.expr) -> tuple[str, ...] | None:
        """
        :param expression: An expression.
        :return: The names a plain dotted name holds, ``None`` for anything else.
        """
        names: list[str] = []
        while isinstance(expression, ast.Attribute):
            names.append(expression.attr)
            expression = expression.value
        if not isinstance(expression, ast.Name):
            return None
        return (expression.id, *reversed(names))

    @property
    def expression(self) -> ast.expr | None:
        """
        The one expression the text is, ``None`` when it is anything else.
        """
        if not (
            self.parses
            and len(self.tree.body) == 1
            and isinstance(self.tree.body[0], ast.Expr)
        ):
            return None
        return self.tree.body[0].value

    @property
    def line_count(self) -> int:
        """
        How many lines the file has, a last one without a line break included.
        """
        is_unended = bool(self.text) and not self.text.endswith("\n")
        return self.text.count("\n") + is_unended

    @staticmethod
    def is_documentation(statement: ast.stmt) -> bool:
        """
        :param statement: A statement.
        :return: Whether it is a bare string, which documents what precedes or holds it.
        """
        return (
            isinstance(statement, ast.Expr)
            and isinstance(statement.value, ast.Constant)
            and isinstance(statement.value.value, str)
        )

    def imported_module(self, node: ast.ImportFrom) -> str:
        """
        :param node: A ``from`` import of the file.
        :return: The dotted path of the module it imports from, resolved against
            :attr:`package` when it is relative and reaches no higher than its root.
        """
        relative = "." * node.level + (node.module or "")
        parents = node.level - 1
        if node.level == 0 or not self.package or parents > len(self.package):
            return relative
        components = list(self.package[: len(self.package) - parents])
        if node.module:
            components.append(node.module)
        return ".".join(components)

    @cached_property
    def import_bindings(self) -> ImportBindings:
        """
        The names the file's imports bind, other than those of ``__future__``, as the
        file spells them.
        """
        return ImportBindings(
            frozenset(
                binding
                for node in ast.walk(self.tree)
                for binding in self.names_imported_by(node)
            )
        )

    def names_imported_by(self, node: ast.AST) -> Iterator[ImportBinding]:
        """
        :param node: A node of the file.
        :return: The names it binds as an import statement, none for any other node or
            an import of ``__future__``.
        """
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield ImportBinding(
                    alias.asname or alias.name.split(".")[0], alias.name
                )
        if isinstance(node, ast.ImportFrom) and node.module != FUTURE_MODULE:
            module = self.imported_module(node)
            for alias in node.names:
                yield ImportBinding(
                    alias.asname or alias.name, f"{module}.{alias.name}"
                )

    @staticmethod
    def referenced_name(expression: ast.expr) -> str | None:
        """
        :param expression: An expression naming something, such as a decorator, a base
            class or an annotation.
        :return: The last name it refers to, ignoring subscripts and calls, ``None``
            when it is no reference.
        """
        if isinstance(expression, ast.Name):
            return expression.id
        if isinstance(expression, ast.Attribute):
            return expression.attr
        if isinstance(expression, ast.Subscript):
            return ParsedSource.referenced_name(expression.value)
        if isinstance(expression, ast.Call):
            return ParsedSource.referenced_name(expression.func)
        if isinstance(expression, ast.Constant) and isinstance(expression.value, str):
            return expression.value.split("[")[0].split(".")[-1].strip()
        return None
