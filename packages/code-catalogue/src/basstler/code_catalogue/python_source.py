"""
What a Python file holds, read from its text alone: its syntax tree and the names its
imports bind.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property

from basstler.json_model import ValidatedJSONModel

FUTURE_MODULE = "__future__"
"""
The module whose imports change how the rest of the file is compiled.
"""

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


# %% the file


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
    def tree(self) -> ast.Module:
        """
        The file's syntax tree.

        :raises SyntaxError: If the file is not valid Python.
        """
        return ast.parse(self.text)

    @cached_property
    def parses(self) -> bool:
        """
        Whether the text is valid Python.
        """
        try:
            return isinstance(self.tree, ast.Module)
        except SyntaxError:
            return False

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
