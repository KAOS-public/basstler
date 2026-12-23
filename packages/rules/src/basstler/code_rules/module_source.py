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
from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from enum import Enum, StrEnum
from functools import cached_property
from pathlib import Path
from types import ModuleType
from typing import override

from basstler.code_rules.identifier_words import IdentifierWords
from basstler.code_rules.parse_attempt import ParseAttempt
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
    def class_named(cls, *, qualified_name: str) -> type | None:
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
    def qualified_name(cls, *, target: object) -> str:
        """
        :param target: A function, class or special form.
        :return: The dotted name a file refers to it by.
        """
        return f"{target.__module__}.{target.__name__}"


# %% the classes a module defines


@dataclass(frozen=True, eq=False, kw_only=True)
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
    def words(self) -> tuple[str, ...]:
        """
        The words of its name.
        """
        return tuple(IdentifierWords.split(identifier=self.node.name))

    @cached_property
    def bases(self) -> tuple[ClassSource | type | None, ...]:
        """
        Its bases, a class from outside the repository being none.
        """
        found = (
            self.module.class_referred_to(
                expression=base.value if isinstance(base, ast.Subscript) else base
            )
            for base in self.node.bases
        )
        # A base of the same name comes from elsewhere, as a star import brings one in.
        return tuple(
            None
            if isinstance(base, ClassSource)
            and base.module is self.module
            and base.node.lineno >= self.node.lineno
            else base
            for base in found
        )

    @cached_property
    def ancestors(self) -> tuple[ClassSource | type | None, ...]:
        """
        Every class above it, a class from outside the repository being none.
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

    @property
    def is_typed_dictionary(self) -> bool:
        """
        Whether its values are read by key, as those of a :class:`typing.TypedDict` are.
        """
        return any(
            definition.module.qualified_name(expression=base)
            == f"{typing.__name__}.{typing.TypedDict.__name__}"
            for definition in (self, *self.ancestors)
            if isinstance(definition, ClassSource)
            for base in definition.node.bases
        )

    @cached_property
    def member_names(self) -> frozenset[str]:
        """
        The names its own body binds.
        """
        return frozenset(ModuleSource.bound_names(statements=self.node.body))

    def inherits(self, *, member_name: str) -> bool:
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

    def is_overridden(self, *, member_name: str) -> bool:
        """
        :param member_name: The name of a member.
        :return: Whether a class of the repository below this one defines it again.
        """
        return any(
            member_name in descendant.member_names
            for descendant in self.module.class_index.descendants(definition=self)
        )

    @cached_property
    def fields(self) -> tuple[FieldSource, ...]:
        """
        The fields its own body annotates, then the annotated parameters its initializer
        stores unchanged under their own names.
        """
        annotated = tuple(
            FieldSource(
                name=statement.target.id,
                annotation=statement.annotation,
                has_default=statement.value is not None,
                node=statement.target,
                owner=self,
            )
            for statement in self.node.body
            if isinstance(statement, ast.AnnAssign)
            and isinstance(statement.target, ast.Name)
        )
        stored = tuple(
            FieldSource(
                name=parameter.arg,
                annotation=parameter.annotation,
                has_default=parameter in initializer.parameters_with_default,
                node=parameter,
                owner=self,
            )
            for initializer in self.module.functions
            if initializer.owner is self and initializer.name == "__init__"
            for parameter in initializer.parameters
            if parameter.annotation is not None
            and parameter.arg in initializer.parameters_stored_unchanged
        )
        return annotated + stored

    @cached_property
    def fields_with_inherited(self) -> dict[str, FieldSource]:
        """
        Every field of it and of the known classes above it, by name, its own first.
        """
        fields: dict[str, FieldSource] = {}
        for definition in (self, *self.ancestors):
            if isinstance(definition, ClassSource):
                for field in definition.fields:
                    fields.setdefault(field.name, field)
        return fields


@dataclass(frozen=True, eq=False, kw_only=True)
class FieldSource:
    """
    An annotated field of a class.
    """

    name: str
    """
    What it is read by.
    """

    annotation: ast.expr
    """
    Its type, as written.
    """

    has_default: bool
    """
    Whether an instance can be made without giving it.
    """

    node: ast.expr | ast.arg
    """
    Where it is declared.
    """

    owner: ClassSource
    """
    The class declaring it.
    """


# %% the functions a module defines


@dataclass(frozen=True, eq=False, kw_only=True)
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
                expression=decorator.func
                if isinstance(decorator, ast.Call)
                else decorator
            )
            for decorator in self.node.decorator_list
        )

    def is_decorated_with(self, *decorators: object) -> bool:
        """
        :param decorators: Functions or classes.
        :return: Whether one of them decorates the function.
        """
        return any(
            StandardModule.qualified_name(target=decorator) in self.decorator_names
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
        a method whose class has a base outside the repository, which may declare it.
        """
        if self.owner is None:
            return True
        return (
            self.owner.is_resolved
            and not self.owner.inherits(member_name=self.name)
            and not self.is_decorated_with(override)
        )

    @property
    def is_nested(self) -> bool:
        """
        Whether another function's body defines it.
        """
        return self.node in self.module.nested_functions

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
            for name in ModuleSource.names_bound_by(node=node)
        )

    @cached_property
    def parameters_with_default(self) -> frozenset[ast.arg]:
        """
        The parameters a call may leave out, those collecting the rest included.
        """
        arguments = self.node.args
        positional = (*arguments.posonlyargs, *arguments.args)
        return frozenset(
            (
                *positional[len(positional) - len(arguments.defaults) :],
                *(
                    parameter
                    for parameter, default in zip(
                        arguments.kwonlyargs, arguments.kw_defaults, strict=True
                    )
                    if default is not None
                ),
                *(
                    parameter
                    for parameter in (arguments.vararg, arguments.kwarg)
                    if parameter is not None
                ),
            )
        )

    @cached_property
    def parameters_stored_unchanged(self) -> frozenset[str]:
        """
        The parameters its body assigns to the instance's attribute of the same name.
        """
        if self.bound_parameter is None:
            return frozenset()
        return frozenset(
            node.value.id
            for node in self.body_nodes
            if isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Name)
            and any(
                isinstance(target, ast.Attribute)
                and target.attr == node.value.id
                and isinstance(target.value, ast.Name)
                and target.value.id == self.bound_parameter.arg
                for target in node.targets
            )
        )

    @cached_property
    def statements_after_docstring(self) -> tuple[ast.stmt, ...]:
        """
        The statements of its own body, its docstring left out.
        """
        has_docstring = ast.get_docstring(self.node, clean=False) is not None
        return tuple(self.node.body[1:] if has_docstring else self.node.body)


# %% the module


class WordForTests(StrEnum):
    """
    The words in the name of a file or directory that say it is for tests.
    """

    TEST = "test"
    """
    One test, or tests.
    """

    TESTS = "tests"
    """
    Several tests.
    """

    TESTING = "testing"
    """
    What tests are helped by.
    """

    CONFIGURATION = "conftest"
    """
    The file pytest is configured in.
    """


class ClassIndex(ABC):
    """
    Finds the classes of other files that one file's classes are related to.
    """

    @abstractmethod
    def imported_class(
        self, *, dotted_name: str, importing_module: ModuleSource
    ) -> ClassSource | None:
        """
        :param dotted_name: What an import names, led by its dots when it is relative.
        :param importing_module: The module holding the import.
        :return: The class it refers to; none when no file read defines it.
        """

    @abstractmethod
    def descendants(self, *, definition: ClassSource) -> tuple[ClassSource, ...]:
        """
        :param definition: A class.
        :return: Every class read that is below it, at any depth.
        """

    @property
    @abstractmethod
    def classes_by_words(self) -> Mapping[tuple[str, ...], ClassSource]:
        """
        Every class outside the tests that alone has its name, by the words of the name.
        """


@dataclass(frozen=True, eq=False, kw_only=True)
class ModuleSource:
    """
    A Python file parsed without running it.
    """

    path: Path
    """
    The file.
    """

    directory: Path
    """
    The root of the repository holding it.
    """

    class_index: ClassIndex
    """
    The classes of the files it is read with.
    """

    @cached_property
    def text(self) -> str:
        """
        The file's text.
        """
        return TextFile(path=self.path).read()

    @cached_property
    def tree(self) -> ast.Module:
        """
        The file's syntax tree.
        """
        return ast.parse(self.text)

    @cached_property
    def parse_error(self) -> SyntaxError | ValueError | None:
        """
        What says that the file is not valid Python; none when it is.
        """
        return ParseAttempt(parse=lambda: self.tree).error

    def text_of(self, *, node: ast.expr | ast.arg) -> str:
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
                prefix = "." * node.level + (f"{source}." if source else "")
                for alias in node.names:
                    imported[alias.asname or alias.name] = f"{prefix}{alias.name}"
        return imported

    @cached_property
    def star_imports(self) -> tuple[str, ...]:
        """
        What the dotted name of a name each star import may bring in starts with.
        """
        return tuple(
            "." * node.level + (f"{node.module}." if node.module else "")
            for node in ast.walk(self.tree)
            if isinstance(node, ast.ImportFrom)
            and any(alias.name == "*" for alias in node.names)
        )

    @cached_property
    def is_test(self) -> bool:
        """
        Whether it holds tests, or what only tests use: a word of a directory's name in
        the repository says so, or the first or last word of its own.
        """
        path = self.path.resolve().relative_to(self.directory.resolve())
        words_of_name = IdentifierWords.split(identifier=path.stem)
        words = {
            *words_of_name[:1],
            *words_of_name[-1:],
            *(
                word
                for directory_name in path.parts[:-1]
                for word in IdentifierWords.split(
                    identifier=directory_name.replace("-", "_")
                )
            ),
        }
        return not words.isdisjoint(WordForTests)

    @cached_property
    def global_names(self) -> frozenset[str]:
        """
        The names the module's own statements bind, imports left out.
        """
        return frozenset(self.bound_names(statements=self.tree.body))

    def qualified_name(self, *, expression: ast.expr) -> str | None:
        """
        :param expression: A name or an attribute of one.
        :return: The dotted name of the import or builtin it refers to; none for
            anything else.
        """
        if isinstance(expression, ast.Attribute):
            owner = self.qualified_name(expression=expression.value)
            return None if owner is None else f"{owner}.{expression.attr}"
        if not isinstance(expression, ast.Name):
            return None
        if expression.id in self.imported_names:
            return self.imported_names[expression.id]
        if expression.id not in self.global_names and expression.id in vars(builtins):
            return f"{builtins.__name__}.{expression.id}"
        return None

    def class_referred_to(self, *, expression: ast.expr) -> ClassSource | type | None:
        """
        :param expression: A name or an attribute of one.
        :return: The class it refers to; none when the file does not tell.
        """
        qualified_name = self.qualified_name(expression=expression)
        if qualified_name is not None:
            return StandardModule.class_named(
                qualified_name=qualified_name
            ) or self.class_index.imported_class(
                dotted_name=qualified_name, importing_module=self
            )
        if not isinstance(expression, ast.Name):
            return None
        named = [
            definition
            for definition in self.classes
            if definition.node.name == expression.id
        ]
        return named[0] if len(named) == 1 else None

    @staticmethod
    def required_type(*, annotation: ast.expr) -> ast.expr:
        """
        :param annotation: An annotation.
        :return: The type it names, unquoted and without the ``None`` it allows beside
            exactly one other type.

        >>> union = ast.parse("'Branch | None'", mode="eval").body
        >>> ast.unparse(ModuleSource.required_type(annotation=union))
        'Branch'
        """
        if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
            parsed = ast.parse(f"({annotation.value})", mode="eval")
            return ModuleSource.required_type(annotation=parsed.body)
        if isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
            sides = (annotation.left, annotation.right)
            others = [side for side in sides if ast.unparse(side) != str(None)]
            if len(others) == 1:
                return ModuleSource.required_type(annotation=others[0])
        if (
            isinstance(annotation, ast.Subscript)
            and ast.unparse(annotation.value).rpartition(".")[2] == "Optional"
        ):
            return ModuleSource.required_type(annotation=annotation.slice)
        return annotation

    def annotated_class(self, *, annotation: ast.expr) -> ClassSource | type | None:
        """
        :param annotation: An annotation.
        :return: The class whose instance it asks for, ``None`` beside it or not; none
            for a union or a container.
        """
        return self.class_referred_to(
            expression=self.required_type(annotation=annotation)
        )

    @cached_property
    def classes(self) -> tuple[ClassSource, ...]:
        """
        Every class the module defines, at any depth.
        """
        return tuple(
            ClassSource(node=node, module=self)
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
            FunctionSource(node=node, module=self, owner=owners.get(node))
            for node in ast.walk(self.tree)
            if isinstance(node, FunctionNode)
        )

    @cached_property
    def nested_functions(self) -> frozenset[FunctionNode]:
        """
        The functions defined in the body of another.
        """
        return frozenset(
            node
            for function in self.functions
            for node in function.body_nodes
            if isinstance(node, FunctionNode)
        )

    @classmethod
    def bound_names(cls, *, statements: list[ast.stmt]) -> Iterator[str]:
        """
        :param statements: The body of a module or class.
        :return: The names they bind in that body, those in its branches included.
        """
        for statement in statements:
            if isinstance(statement, FunctionNode | ast.ClassDef):
                yield statement.name
                continue
            for node in ast.walk(statement):
                yield from cls.names_bound_by(node=node)

    @staticmethod
    def names_bound_by(*, node: ast.AST) -> tuple[str, ...]:
        """
        :param node: One node, its children left out.
        :return: The name it assigns or defines, if any.
        """
        if isinstance(node, FunctionNode | ast.ClassDef):
            return (node.name,)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store | ast.Del):
            return (node.id,)
        return ()
