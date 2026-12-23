"""
Checkers of ``AGENTS.md`` rules the abstract syntax tree of one file decides.
"""

from __future__ import annotations

import ast
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import override

from basstler.code_rules.checker import CodeRuleChecker, CodeRuleViolation
from basstler.text_file import TextFile

# %% the base


class ParsedFileChecker(CodeRuleChecker, ABC):
    """
    Finds the syntax tree nodes of a file that break one rule.
    """

    description: str
    """
    What is wrong and how to fix it, as one sentence fragment.
    """

    @abstractmethod
    def offending_nodes(
        self, *, module: ast.Module, source: str
    ) -> Iterator[ast.stmt | ast.expr]:
        """
        :param module: The file's syntax tree.
        :param source: The file's text.
        :return: Every node that breaks the rule.
        """

    @override
    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        source = TextFile(path=path).read()
        module = ast.parse(source)
        for node in self.offending_nodes(module=module, source=source):
            yield CodeRuleViolation(
                path=path,
                first_line=node.lineno,
                last_line=node.lineno,
                description=self.description,
            )


# %% try-except


@dataclass(frozen=True, kw_only=True)
class TryExceptChecker(ParsedFileChecker):
    """
    Finds every ``try`` that catches an exception; one with only a ``finally`` is not.
    """

    description: str = "catches an exception; let it end the program, or test for it"
    """
    What is wrong and how to fix it.
    """

    @override
    def offending_nodes(
        self, *, module: ast.Module, source: str
    ) -> Iterator[ast.stmt | ast.expr]:
        for node in ast.walk(module):
            if isinstance(node, ast.Try | ast.TryStar) and node.handlers:
                yield node


# %% getattr


@dataclass(frozen=True, kw_only=True)
class GetattrChecker(ParsedFileChecker):
    """
    Finds every call of the builtin ``getattr``.
    """

    description: str = "reads an attribute with getattr; read it with a dot"
    """
    What is wrong and how to fix it.
    """

    @override
    def offending_nodes(
        self, *, module: ast.Module, source: str
    ) -> Iterator[ast.stmt | ast.expr]:
        for node in ast.walk(module):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == getattr.__name__
            ):
                yield node


# %% dataclasses that are not frozen


class DataclassWord(StrEnum):
    """
    The words of a dataclass declaration the check reads.
    """

    DECORATOR = "dataclass"
    """
    The decorator.
    """

    FROZEN = "frozen"
    """
    Its argument making the instances read-only.
    """


class NeutralBase(StrEnum):
    """
    A base class that leaves open whether the class is frozen.
    """

    ABSTRACT = "ABC"
    """
    The base of abstract classes.
    """

    GENERIC = "Generic"
    """
    The base of generic classes.
    """


@dataclass(frozen=True, kw_only=True)
class UnfrozenDataclassChecker(ParsedFileChecker):
    """
    Finds dataclasses that are not frozen though their file never changes a field.

    A class with another base is left out: the base may be what keeps it unfrozen.
    """

    description: str = (
        "is a dataclass that is not frozen though its file never changes it; freeze it"
    )
    """
    What is wrong and how to fix it.
    """

    changing_methods: frozenset[str] = frozenset(
        {
            "add",
            "append",
            "clear",
            "discard",
            "extend",
            "insert",
            "pop",
            "popleft",
            "remove",
            "setdefault",
            "update",
        }
    )
    """
    The methods of the builtin collections that change them.
    """

    @override
    def offending_nodes(
        self, *, module: ast.Module, source: str
    ) -> Iterator[ast.stmt | ast.expr]:
        for node in ast.walk(module):
            if (
                isinstance(node, ast.ClassDef)
                and self.is_unfrozen_dataclass(definition=node)
                and self.has_only_neutral_bases(definition=node)
                and not self.changes_itself(definition=node)
                and not self.is_set_from_outside(definition=node, module=module)
            ):
                yield node

    @staticmethod
    def is_unfrozen_dataclass(*, definition: ast.ClassDef) -> bool:
        """
        :return: Whether the class is decorated as a dataclass without ``frozen=True``.
        """
        for decorator in definition.decorator_list:
            is_call = isinstance(decorator, ast.Call)
            named = decorator.func if is_call else decorator
            if ast.unparse(named).split(".")[-1] != DataclassWord.DECORATOR:
                continue
            return not is_call or not any(
                keyword.arg == DataclassWord.FROZEN
                and ast.unparse(keyword.value) == str(True)
                for keyword in decorator.keywords
            )
        return False

    @staticmethod
    def has_only_neutral_bases(*, definition: ast.ClassDef) -> bool:
        """
        :return: Whether no base of the class can be a dataclass.
        """
        return all(
            ast.unparse(base).split("[")[0].split(".")[-1] in set(NeutralBase)
            for base in definition.bases
        )

    def changes_itself(self, *, definition: ast.ClassDef) -> bool:
        """
        :return: Whether a statement in the class changes a field of ``self``.
        """
        return any(
            self.is_change_of_self(node=node)
            for method in definition.body
            for node in ast.walk(method)
        )

    @staticmethod
    def is_set_from_outside(*, definition: ast.ClassDef, module: ast.Module) -> bool:
        """
        :return: Whether the module assigns to an attribute named as a field of the class.
        """
        fields = {
            statement.target.id
            for statement in definition.body
            if isinstance(statement, ast.AnnAssign)
            and isinstance(statement.target, ast.Name)
        }
        return any(
            isinstance(node, ast.Attribute)
            and isinstance(node.ctx, ast.Store)
            and node.attr in fields
            for node in ast.walk(module)
        )

    def is_change_of_self(self, *, node: ast.AST) -> bool:
        """
        :return: Whether the node assigns to a field of ``self``, to an entry of one,
            deletes one, or calls one of :attr:`changing_methods` on one.
        """
        if isinstance(node, ast.Attribute | ast.Subscript):
            return isinstance(node.ctx, ast.Store | ast.Del) and self.starts_at_self(
                expression=node
            )
        return (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in self.changing_methods
            and self.starts_at_self(expression=node.func.value)
        )

    @staticmethod
    def starts_at_self(*, expression: ast.expr) -> bool:
        """
        :return: Whether the expression reads a field of ``self``, or an entry of one.
        """
        if not isinstance(expression, ast.Attribute | ast.Subscript):
            return False
        owner = expression.value
        while isinstance(owner, ast.Attribute | ast.Subscript):
            owner = owner.value
        return isinstance(owner, ast.Name) and owner.id == "self"


# %% files without sections


@dataclass(frozen=True, kw_only=True)
class MissingSectionsChecker(ParsedFileChecker):
    """
    Finds files with several top-level definitions and no ``# %%`` header.
    """

    description: str = "has no `# %%` section header; divide the file into sections"
    """
    What is wrong and how to fix it.
    """

    section_marker: str = "# %%"
    """
    What a section header starts with.
    """

    undivided_definitions: int = 1
    """
    The most top-level functions and classes a file may hold without a header: a single
    one leaves nothing to divide.
    """

    @override
    def offending_nodes(
        self, *, module: ast.Module, source: str
    ) -> Iterator[ast.stmt | ast.expr]:
        definitions = [
            node
            for node in module.body
            if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
        ]
        if len(definitions) <= self.undivided_definitions:
            return
        if any(line.startswith(self.section_marker) for line in source.splitlines()):
            return
        yield module.body[0]
