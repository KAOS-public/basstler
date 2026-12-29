"""
Finds dataclasses whose fields, and methods whose parameters, can be passed
positionally.

Moved from krrood's development tools :cite:`krrood`.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import Enum, StrEnum
from pathlib import Path
from typing import override

from krrood.patterns.called_positionally import called_positionally
from krrood.utils import recursive_subclasses

from basstler.code_rules.checker import (
    CheckedFile,
    CodeRuleChecker,
    CodeRuleViolation,
)
from basstler.code_rules.imported_module import (
    ImportedModule,
    InstalledCode,
    QualifiedNamePart,
)
from basstler.git.commands import GitCommandRunner
from basstler.python_source_file import PythonSourceFile

# %% the source vocabulary


class DataclassSyntax(StrEnum):
    """
    The names a dataclass declaration is written with.
    """

    DECORATOR = "dataclass"
    """
    The decorator, imported or reached through :mod:`dataclasses`.
    """

    KEYWORD_ONLY = "kw_only"
    """
    The decorator argument making every field keyword-only.
    """

    @classmethod
    def decorator_of_class(cls, *, node: ast.ClassDef) -> ast.expr | None:
        """
        :return: The decorator making *node* a dataclass; none when it is not one.
        """
        for decorator in node.decorator_list:
            target = decorator.func if isinstance(decorator, ast.Call) else decorator
            if isinstance(target, ast.Attribute):
                name = target.attr
            elif isinstance(target, ast.Name):
                name = target.id
            else:
                continue
            if name == cls.DECORATOR:
                return decorator
        return None


class ImplicitArgumentDecorator(StrEnum):
    """
    The decorators deciding whether a method receives an implicit first argument.
    """

    STATIC_METHOD = "staticmethod"
    """
    Makes a method receive no instance and no class.
    """


@dataclass(frozen=True)
class NameDispatch:
    """
    An installed base class that calls the methods of its subclasses whose names start
    with a prefix, passing their arguments positionally.
    """

    base: type
    """
    The base class.
    """

    method_prefix: str
    """
    The start of the names of the methods it calls.
    """


class NameDispatchingBase(NameDispatch, Enum):
    """
    The installed base classes dispatching to methods by name.
    """

    NODE_VISITOR = (ast.NodeVisitor, "visit_")
    """
    Calls ``visit_<node class name>`` for each syntax tree node it visits.
    """


class PositionallyCalledAccessor(StrEnum):
    """
    The property accessors Python calls with a positional argument.
    """

    SETTER = "setter"
    """
    Assigns the property.
    """

    DELETER = "deleter"
    """
    Deletes the property.
    """


# %% walking the classes of a file


@dataclass(frozen=True, kw_only=True)
class ClassDefinition:
    """
    A class definition in a source file.
    """

    node: ast.ClassDef
    """
    The definition's syntax tree.
    """

    scope: tuple[str, ...]
    """
    The parts of the class's qualified name.
    """


@dataclass(frozen=True, kw_only=True)
class FunctionDefinition:
    """
    A function or method definition in a source file.
    """

    node: ast.FunctionDef | ast.AsyncFunctionDef
    """
    The definition's syntax tree.
    """

    class_scope: tuple[str, ...]
    """
    The parts of the qualified name of the class it is a method of; empty for a function.
    """


@dataclass(frozen=True, kw_only=True)
class SourceClasses:
    """
    The class definitions of one source file.
    """

    path: Path
    """
    The source file.
    """

    def definitions(self) -> Iterator[ClassDefinition]:
        """
        :return: Every class definition in the file, at any depth.
        """
        yield from self.definitions_below(
            parent=PythonSourceFile(path=self.path).syntax_tree(), scope=()
        )

    def functions(self) -> Iterator[FunctionDefinition]:
        """
        :return: Every function and method definition in the file, at any depth.
        """
        tree = PythonSourceFile(path=self.path).syntax_tree()
        scope_by_method = {
            method: definition.scope
            for definition in self.definitions_below(parent=tree, scope=())
            for method in definition.node.body
        }
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                yield FunctionDefinition(
                    node=node, class_scope=scope_by_method.get(node, ())
                )

    def definitions_below(
        self, *, parent: ast.AST, scope: tuple[str, ...]
    ) -> Iterator[ClassDefinition]:
        """
        :param scope: The parts of the qualified name of what encloses *parent*; empty
            at module level.
        :return: The class definitions below *parent*.
        """
        for node in ast.iter_child_nodes(parent):
            if isinstance(node, ast.ClassDef):
                class_scope = (*scope, node.name)
                yield ClassDefinition(node=node, scope=class_scope)
                yield from self.definitions_below(parent=node, scope=class_scope)
                continue
            inner_scope = (
                (*scope, node.name, QualifiedNamePart.LOCALS)
                if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
                else scope
            )
            yield from self.definitions_below(parent=node, scope=inner_scope)


# %% enum mixins


@dataclass(frozen=True, kw_only=True)
class EnumMixinCandidate:
    """
    A class that an :class:`~enum.Enum` of its repository may mix in.
    """

    cls: type
    """
    The class.
    """

    imported: ImportedModule
    """
    The module defining it.
    """

    @property
    def is_used(self) -> bool:
        """
        Whether an :class:`~enum.Enum` of its repository subclasses it.
        """
        if any(
            issubclass(subclass, Enum) for subclass in recursive_subclasses(self.cls)
        ):
            return True
        return any(
            base.__qualname__ == self.cls.__qualname__
            and self.imported.defines(cls=base)
            for enumeration in self.enums_naming()
            for base in enumeration.__mro__
        )

    def enums_naming(self) -> Iterator[type[Enum]]:
        """
        :return: The enums in the importable modules of the repository that name it.
        """
        files = GitCommandRunner(
            working_directory=self.imported.path.resolve().parent
        ).files_holding(
            texts=(self.cls.__name__, Enum.__name__),
            file_pattern=CheckedFile.PYTHON_SOURCE,
        )
        for file in files:
            candidate = ImportedModule(path=file)
            if candidate.module is None:
                continue
            for definition in SourceClasses(path=file).definitions():
                found = candidate.class_named(scope=definition.scope)
                if found is not None and issubclass(found, Enum):
                    yield found


# %% dataclasses


@dataclass(frozen=True, kw_only=True)
class PositionalFieldsChecker(CodeRuleChecker):
    """
    Finds the dataclasses not declared with ``kw_only=True``; a dataclass an
    :class:`~enum.Enum` mixes in is exempt, as the enum passes member values
    positionally.
    """

    @override
    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        imported = ImportedModule(path=path)
        for definition in SourceClasses(path=path).definitions():
            decorator = DataclassSyntax.decorator_of_class(node=definition.node)
            if decorator is None or self.is_keyword_only(decorator=decorator):
                continue
            cls = imported.class_named(scope=definition.scope)
            if (
                cls is not None
                and EnumMixinCandidate(cls=cls, imported=imported).is_used
            ):
                continue
            yield CodeRuleViolation(
                path=path,
                first_line=decorator.lineno,
                last_line=decorator.end_lineno,
                description=f"dataclass {definition.node.name} takes its fields "
                f"positionally; declare it with `@{DataclassSyntax.DECORATOR}"
                f"({DataclassSyntax.KEYWORD_ONLY}=True)`",
            )

    @staticmethod
    def is_keyword_only(*, decorator: ast.expr) -> bool:
        """
        :return: Whether *decorator* is called with ``kw_only=True``.
        """
        if not isinstance(decorator, ast.Call):
            return False
        return any(
            keyword.arg == DataclassSyntax.KEYWORD_ONLY
            and isinstance(keyword.value, ast.Constant)
            and keyword.value.value is True
            for keyword in decorator.keywords
        )


# %% methods


@dataclass(frozen=True, kw_only=True)
class PositionalParametersChecker(CodeRuleChecker):
    """
    Finds the methods taking a parameter besides ``self`` or ``cls`` that can be passed
    positionally, apart from those whose callers pass positionally: dunder methods,
    property setters and deleters, overrides of an installed base class's method, and
    methods marked with :func:`called_positionally`.
    """

    installed_code: InstalledCode = field(default_factory=InstalledCode)
    """
    The code whose base classes call the methods overriding theirs.
    """

    @override
    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        imported = ImportedModule(path=path)
        for definition in SourceClasses(path=path).definitions():
            for method in definition.node.body:
                if not isinstance(method, ast.FunctionDef | ast.AsyncFunctionDef):
                    continue
                if not self.takes_positional_parameters(method=method):
                    continue
                if self.may_be_called_positionally(
                    definition=definition, method=method, imported=imported
                ):
                    continue
                yield CodeRuleViolation(
                    path=path,
                    first_line=method.lineno,
                    last_line=self.last_parameter_line(method=method),
                    description=f"method {definition.node.name}.{method.name} takes "
                    "parameters positionally; put a `*` before them",
                )

    @staticmethod
    def takes_positional_parameters(
        *, method: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> bool:
        """
        :return: Whether a caller can pass a named parameter of *method* positionally,
            besides the instance or class the method receives.
        """
        implicit_arguments = (
            0
            if any(
                isinstance(decorator, ast.Name)
                and decorator.id == ImplicitArgumentDecorator.STATIC_METHOD
                for decorator in method.decorator_list
            )
            else 1
        )
        positional = [*method.args.posonlyargs, *method.args.args]
        return len(positional) > implicit_arguments

    @staticmethod
    def last_parameter_line(*, method: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
        """
        :param method: A method taking a parameter.
        :return: The line its last parameter ends on.
        """
        return max(
            node.end_lineno
            for node in ast.walk(method.args)
            if isinstance(node, ast.arg | ast.expr)
        )

    def may_be_called_positionally(
        self,
        *,
        definition: ClassDefinition,
        method: ast.FunctionDef | ast.AsyncFunctionDef,
        imported: ImportedModule,
    ) -> bool:
        """
        :param definition: The class defining *method*.
        :param imported: The module defining the class, imported only where the source
            alone does not tell.
        :return: Whether Python or an installed base class may call *method* with
            positional arguments. For a class with bases that cannot be imported, this
            cannot be ruled out.
        """
        if method.name.startswith("__") and method.name.endswith("__"):
            return True
        for decorator in method.decorator_list:
            if isinstance(decorator, ast.Attribute) and (
                decorator.attr in list(PositionallyCalledAccessor)
                or decorator.attr == called_positionally.__name__
            ):
                return True
            if (
                isinstance(decorator, ast.Name)
                and decorator.id == called_positionally.__name__
            ):
                return True
        if not definition.node.bases:
            return False
        cls = imported.class_named(scope=definition.scope)
        if cls is None:
            return True
        return self.installed_code.defines_inherited_method(
            cls=cls, method_name=method.name
        ) or any(
            issubclass(cls, dispatch.base)
            and method.name.startswith(dispatch.method_prefix)
            for dispatch in NameDispatchingBase
        )
