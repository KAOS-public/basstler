"""
The pieces of a commit's code that run as a whole, and how a call reaches each.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from enum import StrEnum
from functools import cached_property

from basstler.code_catalogue.effects.certainty import OpenReason
from basstler.code_catalogue.effects.values import Suspension, UnitKey
from basstler.code_catalogue.python_source import ParsedSource
from basstler.code_catalogue.reader import DefinitionReader
from basstler.code_catalogue.references import DefinitionPlace
from basstler.code_catalogue.resolution import ImportResolver, NameTarget
from basstler.code_catalogue.scopes import (
    FunctionNode,
    LocalPath,
    ReadingContext,
    ScopeKind,
    ScopeReader,
)
from basstler.code_catalogue.source_module import SourceModule

# %% what a decorator makes of a function


class DecoratorMeaning(StrEnum):
    """
    What a decorator the reading knows does to the function below it.
    """

    KEEPS = "keeps"
    """
    Calling the name runs the function.
    """

    STATIC_METHOD = "static method"
    """
    The function takes no instance.
    """

    CLASS_METHOD = "class method"
    """
    The function takes the class.
    """

    PROPERTY = "property"
    """
    Reading the attribute runs the function.
    """

    REMEMBERS = "remembers"
    """
    Calling the name runs the function, or gives what an earlier call gave.
    """

    REMEMBERED_PROPERTY = "remembered property"
    """
    Reading the attribute runs the function the first time, and gives the same later.
    """

    CONTEXT_MANAGER = "context manager"
    """
    A ``with`` statement runs the generator function around its block.
    """

    ABSTRACT = "abstract"
    """
    No instance exists of a class that does not define the function anew.
    """


KNOWN_DECORATORS = {
    "abc.abstractmethod": DecoratorMeaning.ABSTRACT,
    "builtins.classmethod": DecoratorMeaning.CLASS_METHOD,
    "builtins.property": DecoratorMeaning.PROPERTY,
    "builtins.staticmethod": DecoratorMeaning.STATIC_METHOD,
    "contextlib.asynccontextmanager": DecoratorMeaning.CONTEXT_MANAGER,
    "contextlib.contextmanager": DecoratorMeaning.CONTEXT_MANAGER,
    "functools.cache": DecoratorMeaning.REMEMBERS,
    "functools.cached_property": DecoratorMeaning.REMEMBERED_PROPERTY,
    "functools.lru_cache": DecoratorMeaning.REMEMBERS,
    "functools.wraps": DecoratorMeaning.KEEPS,
    "typing.final": DecoratorMeaning.KEEPS,
    "typing.no_type_check": DecoratorMeaning.KEEPS,
    "typing.overload": DecoratorMeaning.KEEPS,
    "typing.override": DecoratorMeaning.KEEPS,
    "typing_extensions.final": DecoratorMeaning.KEEPS,
    "typing_extensions.overload": DecoratorMeaning.KEEPS,
    "typing_extensions.override": DecoratorMeaning.KEEPS,
}
"""
What each decorator of the standard library the reading knows does.
"""


class PropertyPart(StrEnum):
    """
    The functions of a property besides the one reading it, by the decorator adding one.
    """

    SETTER = "setter"
    """
    Runs when the attribute is assigned.
    """

    DELETER = "deleter"
    """
    Runs when the attribute is deleted.
    """


# %% modules started as the program


class ProgramCheck:
    """
    Tells what a comparison of ``__name__`` with ``"__main__"`` gives.
    """

    @staticmethod
    def is_one(test: ast.AST) -> bool:
        """
        :param test: Some code.
        :return: Whether it asks if its module is the program Python started.
        """
        if not isinstance(test, ast.Compare) or len(test.ops) != 1:
            return False
        compared = {
            side.id
            if isinstance(side, ast.Name)
            else side.value
            if isinstance(side, ast.Constant)
            else None
            for side in (test.left, *test.comparators)
        }
        return compared == {"__name__", "__main__"} and isinstance(
            test.ops[0], (ast.Eq, ast.NotEq)
        )

    @staticmethod
    def answer(test: ast.Compare, is_program: bool) -> bool:
        """
        :param test: Such a comparison.
        :param is_program: Whether the module is the program.
        :return: What it gives.
        """
        return isinstance(test.ops[0], ast.Eq) is is_program

    @classmethod
    def first_line(cls, module: ast.Module) -> int | None:
        """
        :param module: The syntax of a file.
        :return: The line of the first one its top level runs, ``None`` without one.
        """
        return min(
            (node.lineno for node in OwnCode.nodes(module.body) if cls.is_one(node)),
            default=None,
        )


# %% units


UnitNode = ast.Module | FunctionNode | ast.Lambda
"""
The syntax of a unit.
"""


@dataclass(frozen=True, eq=False)
class CodeUnit:
    """
    A module's top level, a function or a lambda.
    """

    key: UnitKey
    """
    What tells it apart.
    """

    reader: DefinitionReader
    """
    What reads the names of its file.
    """

    node: UnitNode
    """
    Its syntax.
    """

    context: ReadingContext
    """
    The place its body is.
    """

    signature_context: ReadingContext
    """
    The place its annotations are read.
    """

    enclosing: UnitKey | None = None
    """
    The function around it whose variables it sees, ``None`` without one.
    """

    class_place: DefinitionPlace | None = None
    """
    The class whose body holds it, ``None`` for any other unit.
    """

    decorated_as: frozenset[DecoratorMeaning] = frozenset()
    """
    What its decorators make of it.
    """

    property_part: PropertyPart | None = None
    """
    Which further function of a property it is, ``None`` for any other unit.
    """

    replacement: OpenReason | None = None
    """
    Why something else may be in its place, ``None`` when nothing can.
    """

    is_program: bool = False
    """
    Whether it is a module's top level as the program Python starts, not as an import.
    """

    @property
    def is_method(self) -> bool:
        """
        Whether its first parameter takes an instance or a class.
        """
        return (
            self.class_place is not None
            and DecoratorMeaning.STATIC_METHOD not in self.decorated_as
            and self.node.name != "__new__"
        )

    @property
    def receiver_name(self) -> str | None:
        """
        The parameter taking what a method is called on, ``None`` without one.
        """
        if not self.is_method:
            return None
        arguments = self.node.args
        return next(
            (one.arg for one in (*arguments.posonlyargs, *arguments.args)), None
        )

    @property
    def is_class_method(self) -> bool:
        """
        Whether its first parameter takes a class.
        """
        return self.class_place is not None and (
            DecoratorMeaning.CLASS_METHOD in self.decorated_as
            or self.node.name in ("__init_subclass__", "__class_getitem__")
        )

    @property
    def is_property(self) -> bool:
        """
        Whether reading the attribute of its name runs it.
        """
        return not self.decorated_as.isdisjoint(
            (DecoratorMeaning.PROPERTY, DecoratorMeaning.REMEMBERED_PROPERTY)
        )

    @property
    def remembers_result(self) -> bool:
        """
        Whether a use of it may give what an earlier one gave instead of running it.
        """
        return not self.decorated_as.isdisjoint(
            (DecoratorMeaning.REMEMBERS, DecoratorMeaning.REMEMBERED_PROPERTY)
        )

    @cached_property
    def kept_expressions(self) -> frozenset[ast.expr]:
        """
        The expressions whose value is bound to a name or returned as it is, not used up
        by the step they stand in.
        """
        steps = [self.node] if isinstance(self.node, ast.Lambda) else self.node.body
        found: set[ast.expr] = set()
        for step in steps:
            for one in ast.walk(step):
                if isinstance(one, (ast.Return, ast.Assign, ast.AnnAssign, ast.Lambda)):
                    kept = one.body if isinstance(one, ast.Lambda) else one.value
                    pending = [] if kept is None else [kept]
                    while pending:
                        expression = pending.pop()
                        found.add(expression)
                        if isinstance(expression, ast.IfExp):
                            pending += [expression.body, expression.orelse]
                        elif isinstance(expression, ast.BoolOp):
                            pending += expression.values
                        elif isinstance(expression, (ast.Tuple, ast.List)):
                            pending += expression.elts
        return frozenset(found)

    @cached_property
    def suspension(self) -> Suspension | None:
        """
        What runs its body when a call only prepares it, ``None`` when a call runs it.
        """
        if DecoratorMeaning.CONTEXT_MANAGER in self.decorated_as:
            return Suspension.ENTERING
        if self.yields:
            return Suspension.ITERATION
        if isinstance(self.node, ast.AsyncFunctionDef):
            return Suspension.AWAITING
        return None

    @cached_property
    def yields(self) -> bool:
        """
        Whether it is a generator function.
        """
        if isinstance(self.node, ast.Module):
            return False
        body = [self.node.body] if isinstance(self.node, ast.Lambda) else self.node.body
        return any(
            isinstance(node, (ast.Yield, ast.YieldFrom)) for node in OwnCode.nodes(body)
        )

    @cached_property
    def local_names(self) -> frozenset[str]:
        """
        The names its body binds.
        """
        if isinstance(self.node, ast.Lambda):
            return frozenset(
                parameter.arg
                for parameter in ast.walk(self.node.args)
                if isinstance(parameter, ast.arg)
            )
        scope = (
            self.reader.module.scopes.top_level
            if isinstance(self.node, ast.Module)
            else self.context.scopes[0]
        )
        return frozenset(scope.bindings)

    @cached_property
    def global_names(self) -> frozenset[str]:
        """
        The names it binds in its module.
        """
        return self.names_declared(ast.Global)

    @cached_property
    def nonlocal_names(self) -> frozenset[str]:
        """
        The names it binds in a function around it.
        """
        return self.names_declared(ast.Nonlocal)

    def names_declared(self, kind: type[ast.Global | ast.Nonlocal]) -> frozenset[str]:
        """
        :param kind: A kind of declaration.
        :return: The names its body declares so.
        """
        if isinstance(self.node, ast.Lambda):
            return frozenset()
        return frozenset(
            name
            for node in OwnCode.nodes(self.node.body)
            if isinstance(node, kind)
            for name in node.names
        )


class OwnCode:
    """
    Walks code without entering the functions, lambdas and classes in it.
    """

    @staticmethod
    def nodes(body: list[ast.AST]) -> Iterator[ast.AST]:
        """
        :param body: Statements or expressions.
        :return: They and every node in them that runs with them, those definitions
            included but not what they hold.
        """
        pending = list(reversed(body))
        while pending:
            node = pending.pop()
            yield node
            if not isinstance(node, (FunctionNode, ast.Lambda, ast.ClassDef)):
                pending.extend(ast.iter_child_nodes(node))


# %% classes


@dataclass(frozen=True, eq=False)
class ClassCode:
    """
    The syntax of a class of the commit.
    """

    place: DefinitionPlace
    """
    Its qualified name and file.
    """

    reader: DefinitionReader
    """
    What reads the names of its file.
    """

    node: ast.ClassDef
    """
    Its definition.
    """

    generic: ReadingContext
    """
    The place its bases are read.
    """

    body: ReadingContext
    """
    The place its body is.
    """


# %% finding both


@dataclass(frozen=True)
class CodeCollector:
    """
    Finds every unit and class of one file.
    """

    module: SourceModule
    """
    The file.
    """

    imports: ImportResolver
    """
    What follows its imports.
    """

    units: list[CodeUnit] = field(default_factory=list)
    """
    The units found so far.
    """

    classes: list[ClassCode] = field(default_factory=list)
    """
    The classes found so far.
    """

    @cached_property
    def reader(self) -> DefinitionReader:
        """
        What reads the names of the file.
        """
        return DefinitionReader(self.module, self.imports)

    def collect(self) -> None:
        """
        Find every unit and class.
        """
        body = self.module.source.tree.body
        imported = CodeUnit(
            UnitKey(self.place(LocalPath())),
            self.reader,
            self.module.source.tree,
            ReadingContext(),
            ReadingContext(),
        )
        self.units.append(imported)
        started_at = ProgramCheck.first_line(self.module.source.tree)
        if started_at is not None:
            key = replace(imported.key, line=started_at)
            self.units.append(replace(imported, key=key, is_program=True))
        self.collect_in(body, ReadingContext(), None, None)

    def place(self, path: LocalPath) -> DefinitionPlace:
        """
        :param path: Where something is in the file.
        :return: Its place.
        """
        return DefinitionPlace(
            path.qualified_name(self.module.path.name), self.module.file
        )

    def collect_in(
        self,
        body: list[ast.AST],
        context: ReadingContext,
        enclosing: UnitKey | None,
        class_place: DefinitionPlace | None,
    ) -> None:
        """
        Find every unit and class in some code.

        :param body: The code.
        :param context: The place it is.
        :param enclosing: The function around it.
        :param class_place: The class whose body it is.
        """
        for node in OwnCode.nodes(body):
            if isinstance(node, FunctionNode):
                self.collect_function(node, context, enclosing, class_place)
            elif isinstance(node, ast.ClassDef):
                self.collect_class(node, context, enclosing)
            elif isinstance(node, ast.Lambda):
                self.collect_lambda(node, context, enclosing)

    def collect_lambda(
        self, node: ast.Lambda, context: ReadingContext, enclosing: UnitKey | None
    ) -> None:
        """
        Record a lambda, and find what it and its defaults hold.

        :param node: The lambda.
        :param context: The place it is.
        :param enclosing: The function around it.
        """
        path = context.member_path("<lambda>")
        key = UnitKey(self.place(path), node.lineno, node.col_offset)
        inside = replace(context, path=path, kind=ScopeKind.FUNCTION)
        self.units.append(CodeUnit(key, self.reader, node, inside, context, enclosing))
        self.collect_in(self.defaults(node.args), context, enclosing, None)
        self.collect_in([node.body], inside, key, None)

    @staticmethod
    def defaults(arguments: ast.arguments) -> list[ast.AST]:
        """
        :param arguments: The parameters of a function.
        :return: Their defaults.
        """
        return [
            default
            for default in (*arguments.defaults, *arguments.kw_defaults)
            if default is not None
        ]

    def collect_function(
        self,
        node: FunctionNode,
        context: ReadingContext,
        enclosing: UnitKey | None,
        class_place: DefinitionPlace | None,
    ) -> None:
        """
        Record a function, and find what it holds.

        :param node: The function.
        :param context: The place it is.
        :param enclosing: The function around it.
        :param class_place: The class whose body it is in.
        """
        self.collect_in(
            [*node.decorator_list, *self.defaults(node.args)], context, enclosing, None
        )
        if ScopeReader.is_overload(node):
            return
        path = context.member_path(node.name)
        generic = context.with_scope(
            self.module.scope_reader.type_parameter_scope(node, path)
        )
        inside = generic.body(path, self.module.scope_reader.function_scope(node, path))
        meanings: set[DecoratorMeaning] = set()
        property_part = None
        replacement = None
        for decorator in node.decorator_list:
            written = ParsedSource.dotted_path(decorator) or ()
            if len(written) == 2 and written[1] in tuple(PropertyPart):
                property_part = PropertyPart(written[1])
                continue
            meaning = self.meaning_of(decorator, context)
            if meaning is None:
                replacement = OpenReason.DECORATED
                continue
            meanings.add(meaning)
        key = UnitKey(self.place(path), node.lineno, node.col_offset)
        self.units.append(
            CodeUnit(
                key,
                self.reader,
                node,
                inside,
                generic,
                enclosing,
                class_place,
                frozenset(meanings),
                property_part,
                replacement,
            )
        )
        self.collect_in(node.body, inside, key, None)

    def meaning_of(
        self, decorator: ast.expr, context: ReadingContext
    ) -> DecoratorMeaning | None:
        """
        :param decorator: A decorator.
        :param context: The place it is.
        :return: What it does, ``None`` when that is not known.
        """
        applied = self.reader.applied(decorator)
        named = self.reader.meaning(applied, context)
        if not isinstance(named, NameTarget):
            return None
        return (
            KNOWN_DECORATORS.get(named.qualified_name) if named.file is None else None
        )

    def collect_class(
        self, node: ast.ClassDef, context: ReadingContext, enclosing: UnitKey | None
    ) -> None:
        """
        Record a class, and find what it holds.

        :param node: The class.
        :param context: The place it is.
        :param enclosing: The function around it.
        """
        self.collect_in(
            [
                *node.decorator_list,
                *node.bases,
                *(keyword.value for keyword in node.keywords),
            ],
            context,
            enclosing,
            None,
        )
        path = context.member_path(node.name)
        generic = context.with_scope(
            self.module.scope_reader.type_parameter_scope(node, path)
        )
        body = generic.body(path, self.module.scope_reader.class_scope(node, path))
        place = self.place(path)
        self.classes.append(ClassCode(place, self.reader, node, generic, body))
        self.collect_in(node.body, body, enclosing, place)
