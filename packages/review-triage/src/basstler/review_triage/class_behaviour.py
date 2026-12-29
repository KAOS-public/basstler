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

    attribute_name: str
    """
    The name assigned or annotated.
    """

    assigned_value: ast.expr | None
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
                return cls(attribute_name=name, assigned_value=value)
        return None


@dataclass(frozen=True, kw_only=True)
class ClassVersion:
    """
    A module's top-level class as one commit defines it.
    """

    module_member: ModuleMember
    """
    The class, by its module and name.
    """

    class_statement: ast.ClassDef
    """
    The statement defining it.
    """

    member_resolver: MemberResolver
    """
    What the names of the commit refer to.
    """

    @classmethod
    def from_member(
        cls, *, module_member: ModuleMember, member_resolver: MemberResolver
    ) -> ClassVersion | None:
        """
        :param module_member: A module's top-level name.
        :param member_resolver: What the names of a commit refer to.
        :return: The class the commit defines by that name, ``None`` when it is not
            proven to be one.
        """
        class_statement = member_resolver.class_definition(member=module_member)
        if class_statement is None:
            return None
        return cls(
            module_member=module_member,
            class_statement=class_statement,
            member_resolver=member_resolver,
        )

    @cached_property
    def body_scope(self) -> NameScope:
        """
        The names its body binds.
        """
        return NameScope.opened_by(node=self.class_statement)

    @cached_property
    def assigned_values(self) -> dict[str, ast.expr]:
        """
        The value of each name its body binds only once, by assigning that value.
        """
        return {
            assignment.attribute_name: assignment.assigned_value
            for statement in self.class_statement.body
            if (assignment := AttributeAssignment.from_statement(statement=statement))
            is not None
            and assignment.assigned_value is not None
            and len(self.body_scope.bindings[assignment.attribute_name]) == 1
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

    def names_bound_above(self, *, attribute_name: str) -> frozenset[str]:
        """
        :param attribute_name: A name of :attr:`assigned_values`.
        :return: The names the statements above its assignment define.
        """
        bound: set[str] = set()
        for statement in self.class_statement.body:
            assignment = AttributeAssignment.from_statement(statement=statement)
            if assignment is not None and assignment.attribute_name == attribute_name:
                break
            bound |= PythonSource.names_defined_by(statement=statement)
        return frozenset(bound)

    def proven_value(
        self, *, attribute_name: str, path_renames: RenameMap
    ) -> str | None:
        """
        :param attribute_name: A name of :attr:`assigned_values`.
        :param path_renames: The renames of the dotted paths its value reads.
        :return: The value's structure, everything it reads written by its renamed
            dotted path; ``None`` when a name in it is not proven, or its value may
            depend on where it is assigned.
        """
        value = self.assigned_values[attribute_name]
        if any(
            isinstance(node, self.expressions_with_own_names)
            for node in ast.walk(value)
        ):
            return None
        writer = ReferenceWriter(
            owner_class=self,
            bound_body_names=self.names_bound_above(attribute_name=attribute_name),
            path_renames=path_renames,
        )
        structure = writer.dump_structure(node=value)
        if (
            writer.unproven_names
            or self.order_dependent_function in writer.written_paths
        ):
            return None
        return structure

    def find_referent(
        self, *, expression: ast.expr, bound_body_names: frozenset[str]
    ) -> Referent | None:
        """
        :param expression: A name or a chain of attributes its body reads.
        :param bound_body_names: The names its body has bound by then.
        :return: What it refers to, ``None`` when it is not proven.
        """
        if isinstance(expression, ast.Attribute):
            value = self.find_referent(
                expression=expression.value, bound_body_names=bound_body_names
            )
            if value is None:
                return None
            return value.attribute_referent(
                attribute_name=expression.attr, resolver=self.member_resolver
            )
        if not isinstance(expression, ast.Name):
            return None
        if expression.id in bound_body_names:
            return ClassAttribute(
                owner=self.module_member, attribute_name=expression.id
            )
        names = self.member_resolver.names_of(module=self.module_member.module)
        if names is None or expression.id in self.body_scope.bindings:
            return None
        return self.member_resolver.top_level_referent(names=names, name=expression.id)


@dataclass(kw_only=True)
class ReferenceWriter(ast.NodeTransformer):
    """
    Writes what the code of a class body reads by its dotted path, so that code of two
    modules compares equal only where it reads the same.
    """

    owner_class: ClassVersion
    """
    The class whose body holds the code.
    """

    bound_body_names: frozenset[str] = frozenset()
    """
    The names the body has bound before the code runs.
    """

    path_renames: RenameMap
    """
    The renames of the dotted paths written.
    """

    written_paths: set[str] = field(default_factory=set)
    """
    Every dotted path written so far.
    """

    unproven_names: set[str] = field(default_factory=set)
    """
    The names left as they are, since what they refer to is not proven.
    """

    unproven_attribute_names: set[str] = field(default_factory=set)
    """
    The names of the attributes left as they are.
    """

    def dump_structure(self, *, node: ast.AST) -> str:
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
        written = self.write_dotted_path(expression=node)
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
        written = self.write_dotted_path(expression=node)
        if written is None:
            self.unproven_attribute_names.add(node.attr)
            return self.generic_visit(node)
        return written

    def write_dotted_path(
        self, *, expression: ast.Name | ast.Attribute
    ) -> ast.Name | None:
        """
        :param expression: A name or a chain of attributes.
        :return: The renamed dotted path of what it refers to, ``None`` when that is not
            proven.
        """
        referent = self.owner_class.find_referent(
            expression=expression, bound_body_names=self.bound_body_names
        )
        if referent is None or referent.dotted_path is None:
            return None
        path = self.path_renames.renamed_identifier(identifier=referent.dotted_path)
        self.written_paths.add(path)
        return ast.Name(id=path, ctx=ast.Load())


# %% what a class gives its members


@dataclass(frozen=True, kw_only=True)
class ClassBehaviour:
    """
    What a class gives each of its members beyond the member's own value.
    """

    attribute_structures: dict[str, str]
    """
    The structure of each method it or an ancestor in the commit defines, and of each
    attribute an ancestor assigns, by name; the nearest definition counts.
    """

    decoration_structures: frozenset[str]
    """
    The structure of the decorators and keywords of the class and those ancestors.
    """

    standard_library_bases: frozenset[str]
    """
    The dotted paths of the standard library's classes it inherits from.
    """

    unproven_names_read: frozenset[str]
    """
    The names its methods read without it being proven what from, such as an attribute
    of ``self``.
    """

    @classmethod
    def from_class(
        cls, *, class_version: ClassVersion, path_renames: RenameMap
    ) -> ClassBehaviour | None:
        """
        :param class_version: A class.
        :param path_renames: The renames of the dotted paths its code reads.
        :return: Its behaviour, ``None`` when an ancestor is not proven, a decorator is
            not the standard library's, or a class body holds other statements than
            definitions and assignments to one name.
        """
        attribute_structures: dict[str, str] = {}
        decoration_structures: set[str] = set()
        standard_library_bases: set[str] = set()
        unproven_names_read: set[str] = set()
        ancestry = [class_version]
        for ancestor in ancestry:
            module_member = ancestor.module_member
            member_resolver = ancestor.member_resolver
            if not (
                member_resolver.is_plain_class(member=module_member)
                and cls.holds_only_attributes(class_statement=ancestor.class_statement)
            ):
                return None
            writer = ReferenceWriter(owner_class=ancestor, path_renames=path_renames)
            decoration_structures.update(
                writer.dump_structure(node=part)
                for part in (
                    *ancestor.class_statement.decorator_list,
                    *ancestor.class_statement.keywords,
                )
            )
            for statement in ancestor.class_statement.body:
                name = cls.given_attribute_name(
                    statement=statement, is_compared_class=ancestor is class_version
                )
                if name is not None and name not in attribute_structures:
                    attribute_structures[name] = writer.dump_structure(node=statement)
            unproven_names_read |= (
                writer.unproven_names | writer.unproven_attribute_names
            )
            for base in member_resolver.base_referents(member=module_member):
                if isinstance(base, StandardLibraryMember):
                    standard_library_bases.add(base.dotted_path)
                    continue
                if not isinstance(base, ModuleMember):
                    return None
                base_class_version = ClassVersion.from_member(
                    module_member=base, member_resolver=member_resolver
                )
                if base_class_version is None:
                    return None
                if base not in {known.module_member for known in ancestry}:
                    ancestry.append(base_class_version)
        return cls(
            attribute_structures=attribute_structures,
            decoration_structures=frozenset(decoration_structures),
            standard_library_bases=frozenset(standard_library_bases),
            unproven_names_read=frozenset(unproven_names_read),
        )

    @staticmethod
    def holds_only_attributes(*, class_statement: ast.ClassDef) -> bool:
        """
        :param class_statement: A class.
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
            for statement in class_statement.body
        )

    @staticmethod
    def given_attribute_name(
        *, statement: ast.stmt, is_compared_class: bool
    ) -> str | None:
        """
        :param statement: A statement of a class body.
        :param is_compared_class: Whether the body is that of the class whose members are compared,
            whose own assignments are those members.
        :return: The name of the attribute it gives them, ``None`` when it gives none.
        """
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return statement.name
        assignment = AttributeAssignment.from_statement(statement=statement)
        return (
            None
            if is_compared_class or assignment is None
            else assignment.attribute_name
        )

    def names_dropped_by(
        self, *, new_behaviour: ClassBehaviour
    ) -> frozenset[str] | None:
        """
        :param new_behaviour: The behaviour of the class members move into.
        :return: The attributes it no longer gives them, ``None`` when it gives them
            anything else than this behaviour did.
        """
        if (
            (self.decoration_structures, self.standard_library_bases)
            != (
                new_behaviour.decoration_structures,
                new_behaviour.standard_library_bases,
            )
            or not new_behaviour.attribute_structures.items()
            <= self.attribute_structures.items()
        ):
            return None
        return frozenset(
            self.attribute_structures.keys() - new_behaviour.attribute_structures.keys()
        )


# %% where a commit reads an attribute


@dataclass(kw_only=True)
class AttributeReadSearch:
    """
    Finds what one commit's Python files read an attribute from, each name searched
    once.
    """

    member_resolver: MemberResolver
    """
    What the commit's names refer to.
    """

    read_sources: dict[str, frozenset[Referent] | None] = field(default_factory=dict)
    """
    What each name searched so far is read from, ``None`` when that is not proven.
    """

    def is_read_only_outside(
        self, *, attribute_name: str, new_class: ModuleMember, old_class: ModuleMember
    ) -> bool:
        """
        :param attribute_name: An attribute's name.
        :param new_class: A class of the commit lacking the attribute.
        :param old_class: The class of the commit giving its members the attribute.
        :return: Whether every use of the name is a read from the old class, one of
            its members, another class or a module.
        """
        if attribute_name not in self.read_sources:
            self.read_sources[attribute_name] = self.find_read_sources(
                attribute_name=attribute_name
            )
        found_sources = self.read_sources[attribute_name]
        return found_sources is not None and all(
            isinstance(read_source, ModuleObject)
            or (
                isinstance(read_source, ClassAttribute)
                and read_source.owner == old_class
            )
            or (
                isinstance(read_source, ModuleMember)
                and read_source != new_class
                and self.member_resolver.class_definition(member=read_source)
                is not None
            )
            for read_source in found_sources
        )

    def find_read_sources(self, *, attribute_name: str) -> frozenset[Referent] | None:
        """
        :param attribute_name: An attribute's name.
        :return: What the commit reads it from, ``None`` when it uses the name in any
            other way or something it is read from is not proven.
        """
        found_sources = {
            read_source
            for module_names in self.member_resolver.modules_naming(word=attribute_name)
            for read_source in self.find_sources_in_module(
                module_names=module_names, attribute_name=attribute_name
            )
        }
        return None if None in found_sources else frozenset(found_sources)

    def find_sources_in_module(
        self, *, module_names: ModuleNames, attribute_name: str
    ) -> Iterator[Referent | None]:
        """
        :param module_names: A module of the commit.
        :param attribute_name: An attribute's name.
        :return: What each use of the name in the module reads it from, ``None`` for a
            use not proven to read it, and for a module that does not parse.
        """
        if not module_names.source.parses:
            yield None
            return
        for node in ast.walk(module_names.source.tree):
            match node:
                case ast.Attribute(
                    attr=read_name,
                    value=ast.Name() | ast.Attribute() as value,
                    ctx=ast.Load(),
                ) if read_name == attribute_name:
                    yield self.member_resolver.module_expression_referent(
                        names=module_names, expression=value
                    )
                case (
                    ast.Attribute(attr=used_name)
                    | ast.Name(id=used_name)
                    | ast.Constant(value=used_name)
                    | ast.keyword(arg=used_name)
                ) if used_name == attribute_name:
                    yield None
