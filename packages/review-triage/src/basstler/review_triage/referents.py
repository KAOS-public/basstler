"""
What the names and attributes of one commit's code are proven to refer to, read from its
source alone.
"""

from __future__ import annotations

import ast
import builtins
import importlib
import importlib.util
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from typing import TYPE_CHECKING

from krrood.patterns.dataclass_instance_enumeration import DataclassInstanceEnum

from basstler.review_triage.name_scopes import ImportedMember, NameScope
from basstler.review_triage.python_source import PythonSource
from basstler.review_triage.renames import (
    DOTTED_NAME_SEPARATOR,
    ModuleMember,
    Referent,
    UnprovenReferent,
)

if TYPE_CHECKING:
    from basstler.review_triage.member_resolver import MemberResolver

# %% what a name refers to


@dataclass(frozen=True, kw_only=True)
class StandardLibraryMember:
    """
    A member of a module of Python's standard library, the builtins included.
    """

    module: str
    """
    The module's dotted path.
    """

    member_name: str
    """
    The name the module binds.
    """

    @property
    def dotted_path(self) -> str:
        """
        The dotted path the member is imported by.
        """
        return f"{self.module}{DOTTED_NAME_SEPARATOR}{self.member_name}"

    @cached_property
    def imported_object(self) -> object:
        """
        The member itself, ``None`` when the module does not bind it or is not installed
        on this platform.
        """
        root = self.module.partition(DOTTED_NAME_SEPARATOR)[0]
        if importlib.util.find_spec(root) is None:
            return None
        return getattr(importlib.import_module(self.module), self.member_name, None)


@dataclass(frozen=True, kw_only=True)
class StandardLibraryReferent(StandardLibraryMember, Referent):
    """
    A member of the standard library, as a name or an attribute refers to it.
    """

    def attribute_referent(
        self, *, attribute_name: str, resolver: MemberResolver
    ) -> Referent:
        return UnprovenReferent()


@dataclass(frozen=True, kw_only=True)
class ClassInstance(Referent):
    """
    The receiver of a method of a module's top-level class: an instance of the class, or
    the class itself in a class method.
    """

    owner: ModuleMember
    """
    The class whose method receives it.
    """

    @property
    def dotted_path(self) -> None:
        return None

    def attribute_referent(
        self, *, attribute_name: str, resolver: MemberResolver
    ) -> Referent:
        return resolver.attribute_owner(
            member=self.owner, attribute_name=attribute_name
        )


class StandardLibraryModule(StrEnum):
    """
    The modules of the standard library whose members the analysis recognises.
    """

    BUILTINS = builtins.__name__
    """
    The module binding the names no module has to import.
    """

    ABSTRACT_BASE_CLASSES = "abc"
    """
    The module declaring abstract base classes and methods.
    """

    FUNCTION_TOOLS = "functools"
    """
    The module of higher-order functions and decorators.
    """

    TYPING = "typing"
    """
    The module of type hints.
    """


class InheritanceBuiltin(StandardLibraryMember, DataclassInstanceEnum):
    """
    The builtins that class inheritance is read through.
    """

    OBJECT = StandardLibraryMember(
        module=StandardLibraryModule.BUILTINS, member_name=object.__name__
    )
    """
    The class every class inherits from.
    """

    SUPER = StandardLibraryMember(
        module=StandardLibraryModule.BUILTINS, member_name=super.__name__
    )
    """
    The function reading the attributes a class inherits.
    """


class ReceivingDecorator(StandardLibraryMember, DataclassInstanceEnum):
    """
    The decorators that leave a method's first parameter its receiver.
    """

    PROPERTY = StandardLibraryMember(
        module=StandardLibraryModule.BUILTINS, member_name=property.__name__
    )
    """
    Makes the method a property's getter.
    """

    CLASS_METHOD = StandardLibraryMember(
        module=StandardLibraryModule.BUILTINS, member_name=classmethod.__name__
    )
    """
    Makes the method receive its class.
    """

    ABSTRACT_METHOD = StandardLibraryMember(
        module=StandardLibraryModule.ABSTRACT_BASE_CLASSES, member_name="abstractmethod"
    )
    """
    Declares the method abstract.
    """

    CACHED_PROPERTY = StandardLibraryMember(
        module=StandardLibraryModule.FUNCTION_TOOLS, member_name="cached_property"
    )
    """
    Makes the method a property computed once per instance.
    """

    OVERRIDE = StandardLibraryMember(
        module=StandardLibraryModule.TYPING, member_name="override"
    )
    """
    Declares that the method overrides one of a base class.
    """


class PropertyAccessor(StrEnum):
    """
    The attributes of a property that decorate another of its accessor methods.
    """

    GETTER = "getter"
    """
    Decorates the method reading the property.
    """

    SETTER = "setter"
    """
    Decorates the method assigning the property.
    """

    DELETER = "deleter"
    """
    Decorates the method deleting the property.
    """


# %% a module's top-level names


@dataclass(frozen=True, kw_only=True)
class ModuleNames:
    """
    One version of a module, read for the names it binds.
    """

    module: str
    """
    The module's dotted path.
    """

    source: PythonSource
    """
    Its source, its relative imports resolved against its package.
    """

    @classmethod
    def from_text(cls, *, module: str, text: str, is_package: bool) -> ModuleNames:
        """
        :param module: The module's dotted path.
        :param text: Its source.
        :param is_package: Whether it is a package initializer.
        :return: The module.
        """
        components = tuple(module.split(DOTTED_NAME_SEPARATOR)) if module else ()
        package = components if is_package else components[:-1]
        return cls(
            module=module, source=PythonSource.from_text(text=text, package=package)
        )

    def overrides_star_imports(
        self, *, name: str, star_imports: tuple[ast.ImportFrom, ...]
    ) -> bool:
        """
        :param name: A name the module's top level binds.
        :param star_imports: The module's star imports that may bind the name.
        :return: Whether its one binding is a top-level import following each of those
            star imports, the name used nowhere before it, so that every use sees it.
        """
        bindings = self.scope.bindings.get(name, ())
        if len(bindings) != 1 or not isinstance(bindings[0], ImportedMember):
            return False
        statement = bindings[0].statement
        if statement not in self.source.tree.body:
            return False
        return all(star.lineno < statement.lineno for star in star_imports) and not any(
            isinstance(node, ast.Name)
            and node.id == name
            and node.lineno < statement.lineno
            for node in ast.walk(self.source.tree)
        )

    @cached_property
    def scope(self) -> NameScope:
        """
        The names its top level binds.
        """
        return NameScope.opened_by(node=self.source.tree)


# %% a class statement


@dataclass(frozen=True, kw_only=True)
class ClassStatement:
    """
    A class statement of a module, read for the names it binds and spells.
    """

    definition: ast.ClassDef
    """
    The statement's syntax.
    """

    @cached_property
    def attribute_names(self) -> frozenset[str]:
        """
        The names its body binds, and those its methods assign to on their first
        parameter.
        """
        names = set(NameScope.opened_by(node=self.definition).bindings)
        for method in self.definition.body:
            if not isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            parameters = (*method.args.posonlyargs, *method.args.args)
            if not parameters:
                continue
            receiver = parameters[0].arg
            names.update(
                node.attr
                for node in ast.walk(method)
                if isinstance(node, ast.Attribute)
                and not isinstance(node.ctx, ast.Load)
                and isinstance(node.value, ast.Name)
                and node.value.id == receiver
            )
        return frozenset(names)

    @cached_property
    def base_words(self) -> frozenset[str]:
        """
        Every name its bases and keywords spell.
        """
        return frozenset(
            word
            for part in (*self.definition.bases, *self.definition.keywords)
            for node in ast.walk(part)
            for word in (
                (node.id,)
                if isinstance(node, ast.Name)
                else (node.attr,)
                if isinstance(node, ast.Attribute)
                else ()
            )
        )
