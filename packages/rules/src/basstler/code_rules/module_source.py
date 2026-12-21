"""
A Python module as its source alone shows it: what its names refer to, and what its
classes and functions declare.
"""

from __future__ import annotations

import abc
import ast
import builtins
import enum
import typing
from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum
from functools import cached_property
from pathlib import Path
from types import ModuleType
from typing import override

from basstler.text_file import TextFile

FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef
"""
The syntax of a function definition.
"""

# %% what a name refers to


class StandardModule(Enum):
    """
    The modules whose classes are looked up without reading a second file.
    """

    BUILTINS = builtins
    """
    The names no file imports.
    """

    ABC = abc
    """
    The abstract base class.
    """

    ENUM = enum
    """
    The enumeration bases.
    """

    TYPING = typing
    """
    The generic and structural bases.
    """

    @property
    def module(self) -> ModuleType:
        """
        The imported module, whose classes are looked up.
        """
        return self.value

    @classmethod
    def class_named(cls, qualified_name: str) -> type | None:
        """
        :param qualified_name: A dotted name.
        :return: The class it names in one of the modules; none when it names none.
        """
        module_name, _, class_name = qualified_name.rpartition(".")
        for member in cls:
            if member.module.__name__ != module_name:
                continue
            found = vars(member.module).get(class_name)
            return found if isinstance(found, type) else None
        return None

    @classmethod
    def qualified_name(cls, target: object) -> str:
        """
        :param target: A function, class or special form.
        :return: The dotted name a file refers to it by.
        """
        return f"{target.__module__}.{target.__name__}"


# %% the classes a module defines


@dataclass(frozen=True, eq=False)
class ClassSource:
    """
    A class defined in a module.
    """

    node: ast.ClassDef
    """
    Its definition.
    """

    module: ModuleSource
    """
    The module defining it.
    """

    @cached_property
    def bases(self) -> tuple[ClassSource | type | None, ...]:
        """
        Its bases, a class of another file being none.
        """
        found = (
            self.module.class_referred_to(
                base.value if isinstance(base, ast.Subscript) else base
            )
            for base in self.node.bases
        )
        # A base of the same name comes from elsewhere, as a star import brings one in.
        return tuple(
            None
            if isinstance(base, ClassSource) and base.node.lineno >= self.node.lineno
            else base
            for base in found
        )

    @cached_property
    def ancestors(self) -> tuple[ClassSource | type | None, ...]:
        """
        Every class above it, a class of another file being none.
        """
        return tuple(
            ancestor
            for base in self.bases
            for ancestor in (
                (base, *base.ancestors) if isinstance(base, ClassSource) else (base,)
            )
        )

    @property
    def is_resolved(self) -> bool:
        """
        Whether every class above it is known.
        """
        return None not in self.ancestors

    @cached_property
    def member_names(self) -> frozenset[str]:
        """
        The names its own body binds.
        """
        return frozenset(ModuleSource.bound_names(self.node.body))

    def inherits(self, member_name: str) -> bool:
        """
        :param member_name: The name of a member.
        :return: Whether a known class above it has that member.
        """
        return member_name in vars(object) or any(
            member_name
            in (
                ancestor.member_names
                if isinstance(ancestor, ClassSource)
                else dir(ancestor)
            )
            for ancestor in self.ancestors
            if ancestor is not None
        )

    @property
    def is_defined_in_a_function(self) -> bool:
        """
        Whether a function's body defines it, so nothing outside can name it.
        """
        return any(
            self.node in function.body_nodes for function in self.module.functions
        )

    def is_overridden(self, member_name: str) -> bool:
        """
        :param member_name: The name of a member.
        :return: Whether a class of the module below this one defines it again.
        """
        return any(
            self in other.ancestors and member_name in other.member_names
            for other in self.module.classes
        )


# %% the functions a module defines


@dataclass(frozen=True, eq=False)
class FunctionSource:
    """
    A function or method defined in a module.
    """

    node: FunctionNode
    """
    Its definition.
    """

    module: ModuleSource
    """
    The module defining it.
    """

    owner: ClassSource | None
    """
    The class whose body defines it; none for a function.
    """

    @property
    def name(self) -> str:
        """
        What it is called by.
        """
        return self.node.name

    @property
    def path(self) -> Path:
        """
        The file defining it.
        """
        return self.module.path

    @property
    def first_line(self) -> int:
        """
        The line of its ``def``, counting from one.
        """
        return self.node.lineno

    @property
    def last_line(self) -> int:
        """
        The line its body ends on, counting from one.
        """
        return self.node.end_lineno or self.node.lineno

    @property
    def is_run_by_pytest(self) -> bool:
        """
        Whether it is a test or a fixture, whose arguments pytest supplies.
        """
        return self.name.startswith("test_") or "pytest.fixture" in self.decorator_names

    @property
    def decorator_names(self) -> tuple[str | None, ...]:
        """
        The dotted name of each decorator, none for one the file does not resolve.
        """
        return tuple(
            self.module.qualified_name(
                decorator.func if isinstance(decorator, ast.Call) else decorator
            )
            for decorator in self.node.decorator_list
        )

    def is_decorated_with(self, *decorators: object) -> bool:
        """
        :param decorators: Functions or classes.
        :return: Whether one of them decorates the function.
        """
        return any(
            StandardModule.qualified_name(decorator) in self.decorator_names
            for decorator in decorators
        )

    @cached_property
    def parameters(self) -> tuple[ast.arg, ...]:
        """
        Every parameter, in the order it is written, the instance or class included.
        """
        arguments = self.node.args
        return tuple(
            argument
            for argument in (
                *arguments.posonlyargs,
                *arguments.args,
                arguments.vararg,
                *arguments.kwonlyargs,
                arguments.kwarg,
            )
            if argument is not None
        )

    @cached_property
    def bound_parameter(self) -> ast.arg | None:
        """
        The parameter that takes the instance, or the class; none where there is none.
        """
        if self.owner is None or self.is_decorated_with(staticmethod):
            return None
        return self.parameters[0] if self.parameters else None

    @property
    def is_instance_method(self) -> bool:
        """
        Whether its first parameter takes the instance.
        """
        return self.bound_parameter is not None and not (
            self.is_decorated_with(classmethod)
            or self.name in ("__new__", "__init_subclass__", "__class_getitem__")
        )

    @property
    def signature_is_its_own(self) -> bool:
        """
        Whether its name and parameters are chosen here: false for an override, and for
        a method whose class has a base in another file, which may declare it.
        """
        if self.owner is None:
            return True
        return (
            self.owner.is_resolved
            and not self.owner.inherits(self.name)
            and not self.is_decorated_with(override)
        )

    @property
    def is_stub(self) -> bool:
        """
        Whether its body does nothing but raise or return a constant, past its
        docstring.
        """
        return all(
            isinstance(statement, ast.Pass | ast.Raise)
            or (
                isinstance(statement, ast.Return)
                and isinstance(statement.value, ast.Constant | None)
            )
            or (
                isinstance(statement, ast.Expr)
                and isinstance(statement.value, ast.Constant)
            )
            for statement in self.node.body
        )

    @cached_property
    def body_nodes(self) -> tuple[ast.AST, ...]:
        """
        Every node of its body, those of the functions in it included.
        """
        return tuple(
            node for statement in self.node.body for node in ast.walk(statement)
        )

    @cached_property
    def assigned_names(self) -> frozenset[str]:
        """
        The names its body binds, at any depth.
        """
        return frozenset(
            name
            for node in self.body_nodes
            for name in ModuleSource.names_bound_by(node)
        )


# %% the module


@dataclass(frozen=True, eq=False)
class ModuleSource:
    """
    A Python file parsed without running it.
    """

    path: Path
    """
    The file.
    """

    @cached_property
    def text(self) -> str:
        """
        The file's text.
        """
        return TextFile(self.path).read()

    @cached_property
    def tree(self) -> ast.Module:
        """
        The file's syntax tree.
        """
        return ast.parse(self.text)

    def text_of(self, node: ast.expr | ast.arg) -> str:
        """
        :param node: Part of the module.
        :return: Its source text, on one line.
        """
        return " ".join((ast.get_source_segment(self.text, node) or "").split())

    @cached_property
    def imported_names(self) -> dict[str, str]:
        """
        The dotted name of what each imported name refers to, by the name it is bound
        to.
        """
        imported: dict[str, str] = {}
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.partition(".")[0]
                    imported[alias.asname or root] = (
                        alias.name if alias.asname else root
                    )
            if isinstance(node, ast.ImportFrom):
                # typing_extensions backports typing under the same names.
                source = (node.module or "").replace("typing_extensions", "typing")
                prefix = "." * node.level + source
                for alias in node.names:
                    imported[alias.asname or alias.name] = f"{prefix}.{alias.name}"
        return imported

    @cached_property
    def global_names(self) -> frozenset[str]:
        """
        The names the module's own statements bind, imports left out.
        """
        return frozenset(self.bound_names(self.tree.body))

    def qualified_name(self, expression: ast.expr) -> str | None:
        """
        :param expression: A name or an attribute of one.
        :return: The dotted name of the import or builtin it refers to; none for
            anything else.
        """
        if isinstance(expression, ast.Attribute):
            owner = self.qualified_name(expression.value)
            return None if owner is None else f"{owner}.{expression.attr}"
        if not isinstance(expression, ast.Name):
            return None
        if expression.id in self.imported_names:
            return self.imported_names[expression.id]
        if expression.id not in self.global_names and expression.id in vars(builtins):
            return f"{builtins.__name__}.{expression.id}"
        return None

    def class_referred_to(self, expression: ast.expr) -> ClassSource | type | None:
        """
        :param expression: A name or an attribute of one.
        :return: The class it refers to; none when the file does not tell.
        """
        qualified_name = self.qualified_name(expression)
        if qualified_name is not None:
            return StandardModule.class_named(qualified_name)
        if not isinstance(expression, ast.Name):
            return None
        named = [
            definition
            for definition in self.classes
            if definition.node.name == expression.id
        ]
        return named[0] if len(named) == 1 else None

    @cached_property
    def classes(self) -> tuple[ClassSource, ...]:
        """
        Every class the module defines, at any depth.
        """
        return tuple(
            ClassSource(node, self)
            for node in ast.walk(self.tree)
            if isinstance(node, ast.ClassDef)
        )

    @cached_property
    def functions(self) -> tuple[FunctionSource, ...]:
        """
        Every function and method the module defines, at any depth.
        """
        owners = {
            statement: definition
            for definition in self.classes
            for statement in definition.node.body
        }
        return tuple(
            FunctionSource(node, self, owners.get(node))
            for node in ast.walk(self.tree)
            if isinstance(node, FunctionNode)
        )

    @classmethod
    def bound_names(cls, statements: list[ast.stmt]) -> Iterator[str]:
        """
        :param statements: The body of a module or class.
        :return: The names they bind in that body, those in its branches included.
        """
        for statement in statements:
            if isinstance(statement, FunctionNode | ast.ClassDef):
                yield statement.name
                continue
            for node in ast.walk(statement):
                yield from cls.names_bound_by(node)

    @staticmethod
    def names_bound_by(node: ast.AST) -> tuple[str, ...]:
        """
        :param node: One node, its children left out.
        :return: The name it assigns or defines, if any.
        """
        if isinstance(node, FunctionNode | ast.ClassDef):
            return (node.name,)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store | ast.Del):
            return (node.id,)
        return ()
