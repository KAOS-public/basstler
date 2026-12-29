"""
What a class of one commit gives its attributes: their values, and the methods,
decorators and base classes that decide how they behave.
"""

from __future__ import annotations

import ast
import copy
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import auto
from functools import cached_property

from basstler.class_property import classproperty
from basstler.review_triage.member_resolver import MemberResolver
from basstler.review_triage.name_scopes import Comprehension, NameScope
from basstler.review_triage.python_source import PythonSource
from basstler.review_triage.referents import ModuleNames, StandardLibraryMember
from basstler.review_triage.renames import (
    DOTTED_NAME_SEPARATOR,
    ClassAttribute,
    ModuleMember,
    ModuleObject,
    Referent,
    RenameMap,
)

# %% a class of one commit


@dataclass(frozen=True, kw_only=True)
class AttributeAssignment:
    """
    A statement of a class body assigning or annotating one name.
    """

    name: str
    """
    The name.
    """

    value: ast.expr | None
    """
    What it is assigned, ``None`` for an annotation alone.
    """

    @classmethod
    def from_statement(cls, *, statement: ast.stmt) -> AttributeAssignment | None:
        """
        :param statement: A statement of a class body.
        :return: The assignment it is, ``None`` for any other statement.
        """
        match statement:
            case (
                ast.Assign(targets=[ast.Name(id=name)], value=value)
                | ast.AnnAssign(target=ast.Name(id=name), value=value)
            ):
                return cls(name=name, value=value)
        return None


@dataclass(frozen=True, kw_only=True)
class ClassVersion:
    """
    A module's top-level class as one commit defines it.
    """

    member: ModuleMember
    """
    The class, by its module and name.
    """

    definition: ast.ClassDef
    """
    The statement defining it.
    """

    resolver: MemberResolver
    """
    What the names of the commit refer to.
    """

    @classmethod
    def from_member(
        cls, *, member: ModuleMember, resolver: MemberResolver
    ) -> ClassVersion | None:
        """
        :param member: A module's top-level name.
        :param resolver: What the names of a commit refer to.
        :return: The class the commit defines by that name, ``None`` when it is not
            proven to be one.
        """
        definition = resolver.class_definition(member=member)
        if definition is None:
            return None
        return cls(member=member, definition=definition, resolver=resolver)

    @cached_property
    def scope(self) -> NameScope:
        """
        The names its body binds.
        """
        return NameScope.opened_by(node=self.definition)

    @cached_property
    def assignments(self) -> dict[str, ast.expr]:
        """
        The value of each name its body binds only once, by assigning that value.
        """
        return {
            assignment.name: assignment.value
            for statement in self.definition.body
            if (assignment := AttributeAssignment.from_statement(statement=statement))
            is not None
            and assignment.value is not None
            and len(self.scope.bindings[assignment.name]) == 1
        }

    @classproperty
    def order_dependent_function(cls) -> str:
        """
        The dotted path of the function whose value depends on the members above it.
        """
        return f"{auto.__module__}{DOTTED_NAME_SEPARATOR}{auto.__name__}"

    @classproperty
    def expressions_with_own_names(cls) -> tuple[type[ast.expr], ...]:
        """
        The expressions that bind names, which a class body does not resolve as its own.
        """
        return ast.Lambda, ast.NamedExpr, *Comprehension.node_types

    def names_bound_above(self, *, name: str) -> frozenset[str]:
        """
        :param name: A name of :attr:`assignments`.
        :return: The names the statements above its assignment define.
        """
        bound: set[str] = set()
        for statement in self.definition.body:
            assignment = AttributeAssignment.from_statement(statement=statement)
            if assignment is not None and assignment.name == name:
                break
            bound |= PythonSource.names_defined_by(statement=statement)
        return frozenset(bound)

    def proven_value(self, *, name: str, renames: RenameMap) -> str | None:
        """
        :param name: A name of :attr:`assignments`.
        :param renames: The renames of the dotted paths its value reads.
        :return: The value's structure, everything it reads written by its renamed
            dotted path; ``None`` when a name in it is not proven, or its value may
            depend on where it is assigned.
        """
        value = self.assignments[name]
        if any(
            isinstance(node, self.expressions_with_own_names)
            for node in ast.walk(value)
        ):
            return None
        writer = ReferenceWriter(
            owner=self, siblings=self.names_bound_above(name=name), renames=renames
        )
        structure = writer.structure(node=value)
        if writer.unproven_names or self.order_dependent_function in writer.paths:
            return None
        return structure

    def referent(
        self, *, expression: ast.expr, siblings: frozenset[str]
    ) -> Referent | None:
        """
        :param expression: A name or a chain of attributes its body reads.
        :param siblings: The names its body has bound by then.
        :return: What it refers to, ``None`` when it is not proven.
        """
        if isinstance(expression, ast.Attribute):
            value = self.referent(expression=expression.value, siblings=siblings)
            if value is None:
                return None
            return value.attribute_referent(
                attribute_name=expression.attr, resolver=self.resolver
            )
        if not isinstance(expression, ast.Name):
            return None
        if expression.id in siblings:
            return ClassAttribute(owner=self.member, attribute_name=expression.id)
        names = self.resolver.names_of(module=self.member.module)
        if names is None or expression.id in self.scope.bindings:
            return None
        return self.resolver.top_level_referent(names=names, name=expression.id)


@dataclass(kw_only=True)
class ReferenceWriter(ast.NodeTransformer):
    """
    Writes what the code of a class body reads by its dotted path, so that code of two
    modules compares equal only where it reads the same.
    """

    owner: ClassVersion
    """
    The class whose body holds the code.
    """

    siblings: frozenset[str] = frozenset()
    """
    The names the body has bound before the code runs.
    """

    renames: RenameMap
    """
    The renames of the dotted paths written.
    """

    paths: set[str] = field(default_factory=set)
    """
    Every dotted path written so far.
    """

    unproven_names: set[str] = field(default_factory=set)
    """
    The names left as they are, since what they refer to is not proven.
    """

    attribute_names: set[str] = field(default_factory=set)
    """
    The names of the attributes left as they are.
    """

    def structure(self, *, node: ast.AST) -> str:
        """
        :param node: Code of the class body, which stays unchanged.
        :return: It dumped as text, what it reads written by its dotted path.
        """
        return ast.dump(self.visit(copy.deepcopy(node)))

    def visit_Name(self, node: ast.Name) -> ast.Name:
        """
        :param node: A name.
        :return: The dotted path of what it refers to, itself when that is not proven.
        """
        written = self.written(expression=node)
        if written is None:
            self.unproven_names.add(node.id)
            return node
        return written

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        """
        :param node: An attribute.
        :return: The dotted path of what it refers to, itself read from its written
            value when that is not proven.
        """
        written = self.written(expression=node)
        if written is None:
            self.attribute_names.add(node.attr)
            return self.generic_visit(node)
        return written

    def written(self, *, expression: ast.Name | ast.Attribute) -> ast.Name | None:
        """
        :param expression: A name or a chain of attributes.
        :return: The renamed dotted path of what it refers to, ``None`` when that is not
            proven.
        """
        referent = self.owner.referent(expression=expression, siblings=self.siblings)
        if referent is None or referent.dotted_path is None:
            return None
        path = self.renames.renamed_identifier(identifier=referent.dotted_path)
        self.paths.add(path)
        return ast.Name(id=path, ctx=ast.Load())


# %% what a class gives its members


@dataclass(frozen=True, kw_only=True)
class ClassBehaviour:
    """
    What a class gives each of its members beyond the member's own value.
    """

    attributes: dict[str, str]
    """
    The structure of each method it or an ancestor in the commit defines, and of each
    attribute an ancestor assigns, by name; the nearest definition counts.
    """

    decorations: frozenset[str]
    """
    The structure of the decorators and keywords of the class and those ancestors.
    """

    outside_bases: frozenset[str]
    """
    The dotted paths of the standard library's classes it inherits from.
    """

    names_read: frozenset[str]
    """
    The names its methods read without it being proven what from, such as an attribute
    of ``self``.
    """

    @classmethod
    def from_class(
        cls, *, version: ClassVersion, renames: RenameMap
    ) -> ClassBehaviour | None:
        """
        :param version: A class.
        :param renames: The renames of the dotted paths its code reads.
        :return: Its behaviour, ``None`` when an ancestor is not proven, a decorator is
            not the standard library's, or a class body holds other statements than
            definitions and assignments to one name.
        """
        attributes: dict[str, str] = {}
        decorations: set[str] = set()
        outside_bases: set[str] = set()
        names_read: set[str] = set()
        ancestry = [version]
        for ancestor in ancestry:
            member, resolver = ancestor.member, ancestor.resolver
            if not (
                resolver.is_plain_class(member=member)
                and cls.holds_only_attributes(definition=ancestor.definition)
            ):
                return None
            writer = ReferenceWriter(owner=ancestor, renames=renames)
            decorations.update(
                writer.structure(node=part)
                for part in (
                    *ancestor.definition.decorator_list,
                    *ancestor.definition.keywords,
                )
            )
            for statement in ancestor.definition.body:
                name = cls.given_name(statement=statement, is_own=ancestor is version)
                if name is not None and name not in attributes:
                    attributes[name] = writer.structure(node=statement)
            names_read |= writer.unproven_names | writer.attribute_names
            for base in resolver.base_referents(member=member):
                if isinstance(base, StandardLibraryMember):
                    outside_bases.add(base.dotted_path)
                    continue
                if not isinstance(base, ModuleMember):
                    return None
                base_version = ClassVersion.from_member(member=base, resolver=resolver)
                if base_version is None:
                    return None
                if base not in {known.member for known in ancestry}:
                    ancestry.append(base_version)
        return cls(
            attributes=attributes,
            decorations=frozenset(decorations),
            outside_bases=frozenset(outside_bases),
            names_read=frozenset(names_read),
        )

    @staticmethod
    def holds_only_attributes(*, definition: ast.ClassDef) -> bool:
        """
        :param definition: A class.
        :return: Whether its body holds only definitions, assignments to one name and
            documentation.
        """
        return all(
            isinstance(
                statement,
                (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Pass),
            )
            or PythonSource.is_documentation(statement=statement)
            or AttributeAssignment.from_statement(statement=statement) is not None
            for statement in definition.body
        )

    @staticmethod
    def given_name(*, statement: ast.stmt, is_own: bool) -> str | None:
        """
        :param statement: A statement of a class body.
        :param is_own: Whether the body is that of the class whose members are compared,
            whose own assignments are those members.
        :return: The name of the attribute it gives them, ``None`` when it gives none.
        """
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return statement.name
        assignment = AttributeAssignment.from_statement(statement=statement)
        return None if is_own or assignment is None else assignment.name

    def missing_from(self, *, successor: ClassBehaviour) -> frozenset[str] | None:
        """
        :param successor: The behaviour of the class members move into.
        :return: The attributes it no longer gives them, ``None`` when it gives them
            anything else than this behaviour did.
        """
        if (self.decorations, self.outside_bases) != (
            successor.decorations,
            successor.outside_bases,
        ) or not successor.attributes.items() <= self.attributes.items():
            return None
        return frozenset(self.attributes.keys() - successor.attributes.keys())


# %% where a commit reads an attribute


@dataclass(kw_only=True)
class AttributeReadSearch:
    """
    Finds what one commit's Python files read an attribute from, each name searched
    once.
    """

    resolver: MemberResolver
    """
    What the commit's names refer to.
    """

    readers: dict[str, frozenset[Referent] | None] = field(default_factory=dict)
    """
    What each name searched so far is read from, ``None`` when that is not proven.
    """

    def is_read_only_outside(
        self, *, name: str, owner: ModuleMember, former_owner: ModuleMember
    ) -> bool:
        """
        :param name: An attribute's name.
        :param owner: A class of the commit lacking the attribute.
        :param former_owner: The class of the commit giving its members the attribute.
        :return: Whether every use of the name is a read from the former owner, one of
            its members, another class or a module.
        """
        if name not in self.readers:
            self.readers[name] = self.read_from(name=name)
        readers = self.readers[name]
        return readers is not None and all(
            isinstance(reader, ModuleObject)
            or (isinstance(reader, ClassAttribute) and reader.owner == former_owner)
            or (
                isinstance(reader, ModuleMember)
                and reader != owner
                and self.resolver.class_definition(member=reader) is not None
            )
            for reader in readers
        )

    def read_from(self, *, name: str) -> frozenset[Referent] | None:
        """
        :param name: An attribute's name.
        :return: What the commit reads it from, ``None`` when it uses the name in any
            other way or something it is read from is not proven.
        """
        readers = {
            reader
            for names in self.resolver.modules_naming(word=name)
            for reader in self.module_readers(names=names, name=name)
        }
        return None if None in readers else frozenset(readers)

    def module_readers(
        self, *, names: ModuleNames, name: str
    ) -> Iterator[Referent | None]:
        """
        :param names: A module of the commit.
        :param name: An attribute's name.
        :return: What each use of the name in the module reads it from, ``None`` for a
            use not proven to read it, and for a module that does not parse.
        """
        if not names.source.parses:
            yield None
            return
        for node in ast.walk(names.source.tree):
            match node:
                case ast.Attribute(
                    attr=attribute_name,
                    value=ast.Name() | ast.Attribute() as value,
                    ctx=ast.Load(),
                ) if attribute_name == name:
                    yield self.resolver.module_expression_referent(
                        names=names, expression=value
                    )
                case (
                    ast.Attribute(attr=used_name)
                    | ast.Name(id=used_name)
                    | ast.Constant(value=used_name)
                    | ast.keyword(arg=used_name)
                ) if used_name == name:
                    yield None
