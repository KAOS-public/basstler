"""
The classes, functions and texts a version's Python source declares, read from its
syntax tree without importing it.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePosixPath

from basstler.python_module import PythonModule

SOURCE_DIRECTORY = "src"
"""
The directory a distribution keeps its importable modules under.
"""

# %% one module


@dataclass(frozen=True, kw_only=True, eq=False)
class ParsedModule:
    """
    One importable module's syntax tree.
    """

    path: PurePosixPath
    """
    The file holding it, from the repository's root.
    """

    tree: ast.Module
    """
    Its syntax tree.
    """

    @classmethod
    def parse(cls, *, path: PurePosixPath, text: str) -> ParsedModule:
        """
        :param path: The file's path from the repository's root.
        :param text: The file's content.
        :return: The module.
        :raises SyntaxError: When *text* is not Python.
        """
        return cls(path=path, tree=ast.parse(text, filename=path.as_posix()))

    @cached_property
    def module(self) -> PythonModule:
        """
        The name it is imported by, or run by for a package's ``__main__``.
        """
        parts = self.path.with_suffix("").parts
        below_source = parts[parts.index(SOURCE_DIRECTORY) + 1 :]
        return PythonModule(
            parts=tuple(
                part for part in below_source if part not in ("__init__", "__main__")
            )
        )

    @cached_property
    def classes(self) -> tuple[DeclaredClass, ...]:
        """
        The classes declared at its top level.
        """
        return tuple(
            DeclaredClass(module=self, node=node)
            for node in self.tree.body
            if isinstance(node, ast.ClassDef)
        )

    @cached_property
    def functions(self) -> tuple[ast.FunctionDef, ...]:
        """
        The functions declared at its top level.
        """
        return tuple(
            node for node in self.tree.body if isinstance(node, ast.FunctionDef)
        )

    @cached_property
    def calls(self) -> tuple[ast.Call, ...]:
        """
        Every call anywhere in it.
        """
        return tuple(node for node in ast.walk(self.tree) if isinstance(node, ast.Call))

    @cached_property
    def runs_as_script(self) -> bool:
        """
        Whether it has a part that runs only under ``python -m``.
        """
        return any(
            isinstance(node, ast.If) and "__main__" in ast.dump(node.test)
            for node in self.tree.body
        )


# %% one class


@dataclass(frozen=True, kw_only=True, eq=False)
class DeclaredClass:
    """
    One class, as its module declares it.
    """

    module: ParsedModule
    """
    The module declaring it.
    """

    node: ast.ClassDef
    """
    Its declaration.
    """

    @cached_property
    def base_names(self) -> tuple[str, ...]:
        """
        The names of its direct base classes, without module or type parameters.
        """
        return tuple(
            name
            for name in (final_name(expression=base) for base in self.node.bases)
            if name is not None
        )

    @cached_property
    def member_values(self) -> dict[str, ast.expr]:
        """
        The expression each name assigned in its body is given.
        """
        return {
            target.id: statement.value
            for statement in self.node.body
            if isinstance(statement, ast.Assign)
            for target in statement.targets
            if isinstance(target, ast.Name)
        }

    @cached_property
    def fields(self) -> tuple[ast.AnnAssign, ...]:
        """
        The annotated names of its body.
        """
        return tuple(
            statement
            for statement in self.node.body
            if isinstance(statement, ast.AnnAssign)
            and isinstance(statement.target, ast.Name)
        )

    @cached_property
    def returned_values(self) -> dict[str, ast.expr]:
        """
        The expression each method that only returns one gives back.
        """
        return {
            method.name: statement.value
            for method in self.node.body
            if isinstance(method, ast.FunctionDef)
            for statement in method.body
            if isinstance(statement, ast.Return) and statement.value is not None
        }

    @cached_property
    def is_abstract(self) -> bool:
        """
        Whether it declares itself abstract or declares an abstract method.
        """
        return "ABC" in self.base_names or any(
            final_name(expression=decorator) == "abstractmethod"
            for method in self.node.body
            if isinstance(method, ast.FunctionDef)
            for decorator in method.decorator_list
        )


def final_name(*, expression: ast.expr) -> str | None:
    """
    :param expression: A name, an attribute, or either with type parameters or arguments.
    :return: The last word of the name, ``None`` for any other expression.
    """
    match expression:
        case ast.Name(id=name) | ast.Attribute(attr=name):
            return name
        case ast.Subscript(value=value) | ast.Call(func=value):
            return final_name(expression=value)
    return None


# %% every module together


@dataclass(frozen=True, kw_only=True, eq=False)
class PythonDeclarations:
    """
    Everything one version's importable modules declare, with names followed across
    them.
    """

    modules: tuple[ParsedModule, ...]
    """
    The modules, in path order.
    """

    @cached_property
    def classes_by_name(self) -> dict[str, DeclaredClass]:
        """
        The first class declared under each name.
        """
        found: dict[str, DeclaredClass] = {}
        for module in self.modules:
            for declared in module.classes:
                found.setdefault(declared.node.name, declared)
        return found

    def ancestor_names(self, *, declared: DeclaredClass) -> frozenset[str]:
        """
        :param declared: A class.
        :return: The names of its bases and of their bases, as far as they are declared
            here; its own name is not among them.
        """
        found: set[str] = set()
        pending = list(declared.base_names)
        while pending:
            name = pending.pop()
            if name in found:
                continue
            found.add(name)
            if name in self.classes_by_name:
                pending.extend(self.classes_by_name[name].base_names)
        return frozenset(found)

    def subclasses_of(self, *names: str) -> Iterator[DeclaredClass]:
        """
        :param names: Class names.
        :return: Every class with one of them among its ancestors.
        """
        for module in self.modules:
            for declared in module.classes:
                if self.ancestor_names(declared=declared).intersection(names):
                    yield declared

    def text_of(self, *, expression: ast.expr, module: ParsedModule) -> str | None:
        """
        :param expression: An expression standing for a text.
        :param module: The module the expression is in, whose own classes come first.
        :return: The text of a literal or of the enum member or class property it names,
            ``None`` when it is anything else.
        """
        match expression:
            case ast.Constant(value=str() as text):
                return text
            case ast.Attribute(value=value, attr="value"):
                return self.text_of(expression=value, module=module)
            case ast.Attribute(value=owner, attr=member):
                declared = self.class_named(
                    name=final_name(expression=owner), module=module
                )
                if declared is not None and member in declared.member_values:
                    return self.text_of(
                        expression=declared.member_values[member],
                        module=declared.module,
                    )
                if declared is not None and member in declared.returned_values:
                    return self.text_of(
                        expression=declared.returned_values[member],
                        module=declared.module,
                    )
        return None

    def class_named(
        self, *, name: str | None, module: ParsedModule
    ) -> DeclaredClass | None:
        """
        :param name: A class's name.
        :param module: The module using the name.
        :return: The class of that name in *module*, else the first one anywhere.
        """
        own = {declared.node.name: declared for declared in module.classes}
        return own.get(name) or self.classes_by_name.get(name)
