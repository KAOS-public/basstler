"""
The names each scope of a Python file binds, and what each binding gives them.
"""

from __future__ import annotations

import ast
from abc import abstractmethod
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from enum import Enum, StrEnum
from functools import cached_property
from typing import TYPE_CHECKING

from krrood.patterns.dataclass_instance_enumeration import DataclassInstanceEnum
from krrood.patterns.interface import Interface

from basstler.class_property import classproperty
from basstler.review_triage.python_source import (
    MappingClass,
    SequenceClass,
    SpecialImportName,
)
from basstler.review_triage.renames import (
    DOTTED_NAME_SEPARATOR,
    ModuleMember,
    ModuleObject,
    Referent,
    UnprovenReferent,
)

if TYPE_CHECKING:
    from basstler.review_triage.member_resolver import MemberResolver
    from basstler.review_triage.referents import ModuleNames


class CodeField(StrEnum):
    """
    The fields of the nodes opening a scope that hold the code running in it.
    """

    BODY = "body"
    """
    The statements, or a lambda's expression.
    """

    ELEMENT = "elt"
    """
    The expression a list, set or generator comprehension gives for each element.
    """

    KEY = "key"
    """
    The expression a dictionary comprehension gives each key with.
    """

    VALUE = "value"
    """
    The expression a dictionary comprehension gives each value with.
    """

    GENERATORS = "generators"
    """
    The ``for`` clauses of a comprehension.
    """


@dataclass(frozen=True, kw_only=True)
class ScopeSyntax:
    """
    A type of node opening a scope of its own.
    """

    node_type: type[ast.AST]
    """
    The type of the node.
    """

    code_fields: frozenset[CodeField] = frozenset({CodeField.BODY})
    """
    The fields holding the code that runs in the scope.
    """


class ScopeOpening(ScopeSyntax, DataclassInstanceEnum):
    """
    The nodes opening a scope that are no comprehension.
    """

    MODULE = ScopeSyntax(node_type=ast.Module)
    """
    A module.
    """

    CLASS = ScopeSyntax(node_type=ast.ClassDef)
    """
    A class body.
    """

    FUNCTION = ScopeSyntax(node_type=ast.FunctionDef)
    """
    A function.
    """

    ASYNCHRONOUS_FUNCTION = ScopeSyntax(node_type=ast.AsyncFunctionDef)
    """
    An ``async`` function.
    """

    LAMBDA = ScopeSyntax(node_type=ast.Lambda)
    """
    A lambda.
    """


@dataclass(frozen=True, kw_only=True)
class ComprehensionSyntax(ScopeSyntax):
    """
    A type of comprehension, whose loop variables a scope of its own binds.
    """

    code_fields: frozenset[CodeField] = frozenset(
        {CodeField.ELEMENT, CodeField.KEY, CodeField.VALUE, CodeField.GENERATORS}
    )
    """
    The fields holding the code that runs in the scope.
    """

    result_class: SequenceClass | MappingClass
    """
    The class of what the comprehension makes.
    """


class Comprehension(ComprehensionSyntax, DataclassInstanceEnum):
    """
    The comprehensions.
    """

    LIST = ComprehensionSyntax(node_type=ast.ListComp, result_class=SequenceClass.LIST)
    """
    A list comprehension.
    """

    SET = ComprehensionSyntax(node_type=ast.SetComp, result_class=SequenceClass.SET)
    """
    A set comprehension.
    """

    DICTIONARY = ComprehensionSyntax(
        node_type=ast.DictComp, result_class=MappingClass.DICTIONARY
    )
    """
    A dictionary comprehension.
    """

    GENERATOR = ComprehensionSyntax(
        node_type=ast.GeneratorExp, result_class=SequenceClass.GENERATOR
    )
    """
    A generator expression.
    """

    @classproperty
    def node_types(cls) -> tuple[type[ast.AST], ...]:
        """
        The types of the comprehensions' nodes.
        """
        return tuple(comprehension.node_type for comprehension in cls)

    @classmethod
    def from_node(cls, *, node: ast.AST) -> Comprehension | None:
        """
        :param node: A node.
        :return: The comprehension it is, ``None`` when it is none.
        """
        return next(
            (
                comprehension
                for comprehension in cls
                if type(node) is comprehension.node_type
            ),
            None,
        )


class BranchingStatement(Enum):
    """
    The statements whose code may run in part, or more than once, by their nodes' types.
    """

    IF = ast.If
    """
    An ``if`` statement.
    """

    FOR = ast.For
    """
    A ``for`` loop.
    """

    ASYNCHRONOUS_FOR = ast.AsyncFor
    """
    An ``async for`` loop.
    """

    WHILE = ast.While
    """
    A ``while`` loop.
    """

    WITH = ast.With
    """
    A ``with`` statement, whose context may swallow an exception.
    """

    ASYNCHRONOUS_WITH = ast.AsyncWith
    """
    An ``async with`` statement.
    """

    TRY = ast.Try
    """
    A ``try`` statement.
    """

    TRY_EXCEPT_GROUP = ast.TryStar
    """
    A ``try`` statement with ``except*`` handlers.
    """

    MATCH = ast.Match
    """
    A ``match`` statement.
    """

    @classproperty
    def node_types(cls) -> tuple[type[ast.stmt], ...]:
        """
        The types of the statements' nodes.
        """
        return tuple(statement.value for statement in cls)


# %% bindings


class NameBinding(Interface):
    """
    One way a scope binds a name, telling what the name refers to afterwards.
    """

    @classproperty
    @abstractmethod
    def defines_own_member(cls) -> bool:
        """
        Whether the binding makes a module's top-level name a member the module itself
        defines.
        """

    @abstractmethod
    def imported_referent(
        self,
        *,
        names: ModuleNames,
        resolver: MemberResolver,
        followed: frozenset[ModuleMember] = frozenset(),
    ) -> Referent:
        """
        :param names: The module holding the binding.
        :param resolver: Proves what the commit's names refer to.
        :param followed: The members whose imports are being followed.
        :return: What the binding imports the name as, an :class:`UnprovenReferent` when
            it imports nothing.
        """


@dataclass(frozen=True, kw_only=True)
class AssignedValue(NameBinding):
    """
    ``name = value``: the name refers to the value.
    """

    value: ast.expr
    """
    The expression assigned.
    """

    @classproperty
    def defines_own_member(cls) -> bool:
        return True

    def imported_referent(
        self,
        *,
        names: ModuleNames,
        resolver: MemberResolver,
        followed: frozenset[ModuleMember] = frozenset(),
    ) -> Referent:
        return UnprovenReferent()


@dataclass(frozen=True, kw_only=True)
class IteratedElement(NameBinding):
    """
    ``for name in iterable``: the name refers to an element of the iterable.
    """

    iterable: ast.expr
    """
    The expression iterated over.
    """

    @classproperty
    def defines_own_member(cls) -> bool:
        return False

    def imported_referent(
        self,
        *,
        names: ModuleNames,
        resolver: MemberResolver,
        followed: frozenset[ModuleMember] = frozenset(),
    ) -> Referent:
        return UnprovenReferent()


@dataclass(frozen=True, kw_only=True)
class DeclaredType(NameBinding):
    """
    An annotated parameter or assignment, or an ``except`` clause: the name refers to an
    instance of what the annotation declares.
    """

    annotation: ast.expr
    """
    The annotation, or the exception class caught.
    """

    @classproperty
    def defines_own_member(cls) -> bool:
        return True

    def imported_referent(
        self,
        *,
        names: ModuleNames,
        resolver: MemberResolver,
        followed: frozenset[ModuleMember] = frozenset(),
    ) -> Referent:
        return UnprovenReferent()


@dataclass(frozen=True, kw_only=True)
class DefinitionReference(NameBinding):
    """
    A binding making the name refer to a class or function the commit defines.
    """

    defined_name: str
    """
    The name the class or function is defined under.
    """


@dataclass(frozen=True, kw_only=True)
class ImportedDefinition(DefinitionReference):
    """
    An import of a module's member: the name refers to a definition of the commit found
    by its name.
    """

    @classproperty
    def defines_own_member(cls) -> bool:
        return False

    def imported_referent(
        self,
        *,
        names: ModuleNames,
        resolver: MemberResolver,
        followed: frozenset[ModuleMember] = frozenset(),
    ) -> Referent:
        return UnprovenReferent()


@dataclass(frozen=True, kw_only=True)
class ImportedMember(ImportedDefinition):
    """
    ``from module import member``: the name refers to that member of that module.
    """

    statement: ast.ImportFrom
    """
    The import statement binding it, whose module may be relative.
    """

    def imported_referent(
        self,
        *,
        names: ModuleNames,
        resolver: MemberResolver,
        followed: frozenset[ModuleMember] = frozenset(),
    ) -> Referent:
        """
        The member its statement imports, unlike
        :meth:`ImportedDefinition.imported_referent`.
        """
        return resolver.member_referent(
            module=names.source.imported_module(node=self.statement),
            member_name=self.defined_name,
            followed=followed,
        )


@dataclass(frozen=True, kw_only=True)
class ImportedModule(NameBinding):
    """
    ``import module``: the name refers to a module.
    """

    module: str
    """
    The dotted path of the module the name refers to.
    """

    @classproperty
    def defines_own_member(cls) -> bool:
        return False

    def imported_referent(
        self,
        *,
        names: ModuleNames,
        resolver: MemberResolver,
        followed: frozenset[ModuleMember] = frozenset(),
    ) -> Referent:
        return ModuleObject(module=self.module)


@dataclass(frozen=True, kw_only=True)
class LocalDefinition(DefinitionReference):
    """
    A ``class`` or ``def`` statement: the name refers to a definition of the file
    itself.
    """

    @classproperty
    def defines_own_member(cls) -> bool:
        return True

    def imported_referent(
        self,
        *,
        names: ModuleNames,
        resolver: MemberResolver,
        followed: frozenset[ModuleMember] = frozenset(),
    ) -> Referent:
        return UnprovenReferent()


@dataclass(frozen=True, kw_only=True)
class UnknownValue(NameBinding):
    """
    Any other binding: what the name refers to is not followed.
    """

    @classproperty
    def defines_own_member(cls) -> bool:
        return False

    def imported_referent(
        self,
        *,
        names: ModuleNames,
        resolver: MemberResolver,
        followed: frozenset[ModuleMember] = frozenset(),
    ) -> Referent:
        return UnprovenReferent()


# %% scopes


@dataclass(frozen=True, kw_only=True)
class BoundName:
    """
    A name some code binds, with how.
    """

    name: str
    """
    The name bound.
    """

    binding: NameBinding
    """
    What it is bound to.
    """


@dataclass(frozen=True, kw_only=True)
class ScopeBindings(Mapping[str, tuple[NameBinding, ...]]):
    """
    The bindings some code makes in its scope: for each name, every one of them, in no
    particular order.
    """

    bound_names: tuple[BoundName, ...] = ()
    """
    Each binding with the name it binds.
    """

    @cached_property
    def bindings_by_name(self) -> dict[str, tuple[NameBinding, ...]]:
        """
        The bindings of :attr:`bound_names`, grouped by the name they bind.
        """
        grouped: dict[str, list[NameBinding]] = {}
        for bound_name in self.bound_names:
            grouped.setdefault(bound_name.name, []).append(bound_name.binding)
        return {name: tuple(bindings) for name, bindings in grouped.items()}

    def __getitem__(self, name: str) -> tuple[NameBinding, ...]:
        """
        :param name: A name.
        :return: Its bindings.
        :raises KeyError: If the code does not bind it.
        """
        return self.bindings_by_name[name]

    def __iter__(self) -> Iterator[str]:
        """
        :return: Each name bound, once.
        """
        return iter(self.bindings_by_name)

    def __len__(self) -> int:
        """
        :return: How many names are bound.
        """
        return len(self.bindings_by_name)


@dataclass(frozen=True, kw_only=True)
class NameScope:
    """
    The names one module, class body, function, lambda or comprehension binds.
    """

    bindings: ScopeBindings = field(default_factory=ScopeBindings)
    """
    The bindings of the names the scope binds.
    """

    class_body: bool = False
    """
    Whether it is a class body, whose names the scopes nested in it do not see.
    """

    star_imports: tuple[ast.ImportFrom, ...] = ()
    """
    Its ``from module import *`` statements, which may bind names they do not list.
    """

    statement_order: StatementOrder | None = None
    """
    Its statements in the order they run, ``None`` for a scope whose code is one
    expression.
    """

    @property
    def imports_everything(self) -> bool:
        """
        Whether a star import may bind names the scope does not list.
        """
        return bool(self.star_imports)

    @staticmethod
    def code_fields(*, node: ast.AST) -> frozenset[CodeField]:
        """
        :param node: A node.
        :return: Its fields holding the code that runs in the scope it opens, none when
            it opens none.
        """
        return next(
            (
                syntax.code_fields
                for syntax in (*ScopeOpening, *Comprehension)
                if type(node) is syntax.node_type
            ),
            frozenset(),
        )

    @classmethod
    def opened_by(cls, *, node: ast.AST) -> NameScope:
        """
        :param node: A node of a type :class:`ScopeOpening` or :class:`Comprehension`
            lists.
        :return: The scope its code runs in.
        """
        if isinstance(node, Comprehension.node_types):
            return cls(bindings=ScopeReader().loop_bindings(generators=node.generators))
        reader = ScopeReader()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            reader.read_parameters(arguments=node.args)
        parameters = reader.bindings
        body = node.body if isinstance(node.body, list) else [node.body]
        reader.read(code=body)
        return cls(
            bindings=reader.bindings,
            class_body=isinstance(node, ast.ClassDef),
            star_imports=tuple(reader.star_imports),
            statement_order=(
                StatementOrder(code=node.body, parameters=parameters)
                if isinstance(node.body, list)
                else None
            ),
        )

    @classmethod
    def from_imports(cls, *, tree: ast.Module) -> NameScope:
        """
        :param tree: A whole file.
        :return: The names its imports bind, in whichever scope they are.
        """
        reader = ScopeReader()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                reader.bound_names.extend(reader.named_bindings(node=node))
        return cls(
            bindings=reader.bindings,
            star_imports=tuple(reader.star_imports),
        )


@dataclass(kw_only=True)
class ScopeReader:
    """
    Collects the bindings of the code of one scope, leaving out the nested scopes.
    """

    bound_names: list[BoundName] = field(default_factory=list)
    """
    Each name bound so far, with how.
    """

    star_imports: list[ast.ImportFrom] = field(default_factory=list)
    """
    The ``from module import *`` statements found so far.
    """

    @classmethod
    def statement_bindings(cls, *, statement: ast.stmt) -> ScopeBindings:
        """
        :param statement: A statement of a scope.
        :return: The bindings it makes in the scope.
        """
        reader = cls()
        reader.read(code=[statement])
        return reader.bindings

    @property
    def bindings(self) -> ScopeBindings:
        """
        The bindings collected so far.
        """
        return ScopeBindings(bound_names=tuple(self.bound_names))

    def read_parameters(self, *, arguments: ast.arguments) -> None:
        """
        Bind each parameter to an instance of its annotation, the collecting ``*`` and
        ``**`` parameters to an unknown value.

        :param arguments: The parameters of a function or lambda.
        """
        for parameter in (
            *arguments.posonlyargs,
            *arguments.args,
            *arguments.kwonlyargs,
        ):
            annotation = parameter.annotation
            self.bound_names.append(
                BoundName(
                    name=parameter.arg,
                    binding=UnknownValue()
                    if annotation is None
                    else DeclaredType(annotation=annotation),
                )
            )
        for collecting in (arguments.vararg, arguments.kwarg):
            if collecting is not None:
                self.bound_names.append(
                    BoundName(name=collecting.arg, binding=UnknownValue())
                )

    def loop_bindings(self, *, generators: list[ast.comprehension]) -> ScopeBindings:
        """
        :param generators: The ``for`` clauses of a comprehension.
        :return: The bindings of their loop variables.
        """
        for generator in generators:
            target = generator.target
            if isinstance(target, ast.Name) and not generator.is_async:
                self.bound_names.append(
                    BoundName(
                        name=target.id, binding=IteratedElement(iterable=generator.iter)
                    )
                )
                continue
            self.bound_names.extend(
                BoundName(name=node.id, binding=UnknownValue())
                for node in ast.walk(target)
                if isinstance(node, ast.Name)
            )
        return self.bindings

    def read(self, *, code: list[ast.AST]) -> None:
        """
        Collect the bindings the code makes in its own scope.

        :param code: The code of the scope.
        """
        known: dict[ast.Name, NameBinding] = {}
        for node in self.scope_nodes(code=code):
            known |= self.known_bindings(node=node)
            if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
                self.bound_names.append(
                    BoundName(name=node.id, binding=known.get(node, UnknownValue()))
                )
            else:
                self.bound_names.extend(self.named_bindings(node=node))
        self.bound_names.extend(
            BoundName(name=name, binding=UnknownValue())
            for node in self.nested_statements(code=code)
            if isinstance(node, (ast.Global, ast.Nonlocal))
            for name in node.names
        )

    @staticmethod
    def nested_statements(*, code: list[ast.AST]) -> Iterator[ast.AST]:
        """
        :param code: Some code.
        :return: Every node of it that is no expression, nested scopes included;
            no expression holds a statement.
        """
        pending = list(code)
        while pending:
            node = pending.pop()
            if isinstance(node, ast.expr):
                continue
            yield node
            pending.extend(ast.iter_child_nodes(node))

    @staticmethod
    def scope_nodes(*, code: list[ast.AST]) -> Iterator[ast.AST]:
        """
        :param code: The code of a scope.
        :return: Every node of it that binds names in the scope, each before its
            children: the nested scopes left out but for the assignment expressions of
            comprehensions.
        """
        pending = list(code)
        while pending:
            node = pending.pop()
            yield node
            if isinstance(node, Comprehension.node_types):
                pending.extend(
                    child
                    for child in ast.iter_child_nodes(node)
                    if not isinstance(child, ast.comprehension)
                )
                pending.extend(
                    part
                    for generator in node.generators
                    for part in (generator.iter, *generator.ifs)
                )
                continue
            scoped = NameScope.code_fields(node=node)
            pending.extend(
                child
                for field_name, value in ast.iter_fields(node)
                if field_name not in scoped
                for child in (value if isinstance(value, list) else [value])
                if isinstance(child, ast.AST)
            )

    @staticmethod
    def known_bindings(*, node: ast.AST) -> dict[ast.Name, NameBinding]:
        """
        :param node: A node of the scope.
        :return: What it binds each name it assigns directly to; an assignment
            expression's value is not followed, since it may use a comprehension's
            loop variables.
        """
        if isinstance(node, ast.Assign):
            return {
                target: AssignedValue(value=node.value)
                for target in node.targets
                if isinstance(target, ast.Name)
            }
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            return {node.target: DeclaredType(annotation=node.annotation)}
        if isinstance(node, ast.For) and isinstance(node.target, ast.Name):
            return {node.target: IteratedElement(iterable=node.iter)}
        return {}

    def named_bindings(self, *, node: ast.AST) -> Iterator[BoundName]:
        """
        :param node: A node of the scope other than a name.
        :return: The names it binds by spelling them, with how.
        """
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            yield BoundName(
                name=node.name, binding=LocalDefinition(defined_name=node.name)
            )
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == SpecialImportName.STAR:
                    self.star_imports.append(node)
                    continue
                yield BoundName(
                    name=alias.asname or alias.name,
                    binding=ImportedMember(defined_name=alias.name, statement=node),
                )
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname is not None:
                    yield BoundName(
                        name=alias.asname, binding=ImportedModule(module=alias.name)
                    )
                    continue
                top_level = alias.name.split(DOTTED_NAME_SEPARATOR)[0]
                yield BoundName(
                    name=top_level, binding=ImportedModule(module=top_level)
                )
        elif isinstance(node, ast.ExceptHandler) and node.name is not None:
            caught = node.type
            yield BoundName(
                name=node.name,
                binding=DeclaredType(annotation=caught)
                if isinstance(caught, (ast.Name, ast.Attribute))
                else UnknownValue(),
            )
        elif isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name is not None:
            yield BoundName(name=node.name, binding=UnknownValue())
        elif isinstance(node, ast.MatchMapping) and node.rest is not None:
            yield BoundName(name=node.rest, binding=UnknownValue())


# %% the order statements run in


@dataclass(frozen=True, kw_only=True)
class StatementPosition:
    """
    Where a statement stands among the statements of a scope.
    """

    block: list[ast.stmt]
    """
    The statements it runs among, in the order they run.
    """

    index: int
    """
    Its index in :attr:`block`.
    """

    owner: ast.stmt | None
    """
    The statement whose block it is, ``None`` for the scope's own code.
    """

    @property
    def statement(self) -> ast.stmt:
        """
        The statement standing here.
        """
        return self.block[self.index]


@dataclass(frozen=True, kw_only=True)
class StatementOrder:
    """
    The statements of one scope in the order they run, telling which bindings of a name
    reach a use of it.
    """

    code: list[ast.stmt]
    """
    The scope's own statements.
    """

    parameters: ScopeBindings
    """
    The bindings of the scope's parameters, which hold before its first statement runs.
    """

    @cached_property
    def positions(self) -> dict[ast.AST, StatementPosition]:
        """
        For each node of the code, nested scopes left out, the position of the innermost
        statement holding it, or of itself for a statement.
        """
        positions: dict[ast.AST, StatementPosition] = {}
        blocks: list[tuple[list[ast.stmt], ast.stmt | None]] = [(self.code, None)]
        while blocks:
            block, owner = blocks.pop()
            for index, statement in enumerate(block):
                position = StatementPosition(block=block, index=index, owner=owner)
                pending: list[ast.AST] = [statement]
                while pending:
                    node = pending.pop()
                    positions[node] = position
                    scoped = NameScope.code_fields(node=node)
                    for field_name, value in ast.iter_fields(node):
                        if field_name in scoped:
                            continue
                        if (
                            isinstance(value, list)
                            and value
                            and all(isinstance(child, ast.stmt) for child in value)
                        ):
                            blocks.append((value, statement))
                            continue
                        children = value if isinstance(value, list) else [value]
                        pending.extend(
                            child for child in children if isinstance(child, ast.AST)
                        )
        return positions

    @cached_property
    def declared_names(self) -> frozenset[str]:
        """
        The names a ``global`` or ``nonlocal`` statement declares anywhere in the code,
        nested scopes included, which code elsewhere may rebind.
        """
        return frozenset(
            name
            for node in ScopeReader.nested_statements(code=self.code)
            if isinstance(node, (ast.Global, ast.Nonlocal))
            for name in node.names
        )

    def reaching_bindings(self, *, use: ast.Name) -> tuple[NameBinding, ...] | None:
        """
        :param use: A name the code reads.
        :return: The bindings of the last statement to bind it before the use, or of
            the parameter when no statement does, when that statement always runs
            completely and nothing may rebind the name in between; ``None`` when the
            order of the statements proves no such thing.
        """
        name = use.id
        if name in self.declared_names:
            return None
        position = self.positions.get(use)
        while position is not None:
            if self.may_rebind_before_use(statement=position.statement, name=name):
                return None
            for earlier in reversed(position.block[: position.index]):
                bindings = ScopeReader.statement_bindings(statement=earlier).get(name)
                if bindings is None:
                    continue
                if isinstance(earlier, BranchingStatement.node_types):
                    return None
                return bindings
            if position.owner is None:
                return self.parameters.get(name)
            position = self.positions[position.owner]
        return None

    @staticmethod
    def may_rebind_before_use(*, statement: ast.stmt, name: str) -> bool:
        """
        :param statement: A statement holding a use of the name.
        :param name: The name used.
        :return: Whether the statement may bind the name before the use runs, which
            only an assignment expression does in a statement that runs once in order.
        """
        if isinstance(statement, BranchingStatement.node_types) and not isinstance(
            statement, ast.If
        ):
            return name in ScopeReader.statement_bindings(statement=statement)
        checked = statement.test if isinstance(statement, ast.If) else statement
        return any(
            isinstance(node, ast.NamedExpr) and node.target.id == name
            for node in ScopeReader.scope_nodes(code=[checked])
        )
