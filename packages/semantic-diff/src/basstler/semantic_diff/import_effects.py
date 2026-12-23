"""
What running a file on import does beyond defining its names.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import PurePosixPath

from basstler.code_catalogue.python_source import ParsedSource
from basstler.semantic_diff.name_places import DefinitionNode, NamePlaces
from basstler.semantic_diff.project_version import (
    ProjectVersion,
    Referent,
    ReferentKind,
)
from basstler.semantic_diff.units import SourceUnit

QUIET_BUILTINS = frozenset(
    {
        "abs", "all", "any", "bool", "bytes", "callable", "chr", "classmethod",
        "complex", "dict", "divmod", "enumerate", "float", "format", "frozenset", "getattr", "hasattr",
        "hash", "hex", "int", "isinstance", "issubclass", "len", "list", "max", "min",
        "object", "oct", "ord", "pow", "property", "range", "repr", "reversed",
        "round", "set", "slice", "sorted", "staticmethod", "str", "sum", "super",
        "tuple", "type", "zip",
    }
)  # fmt: skip
"""
The builtins whose call changes nothing outside its result.
"""

QUIET_LIBRARY_CALLS = (
    "abc.", "collections.", "dataclasses.", "datetime.date", "datetime.timedelta",
    "decimal.Decimal", "enum.", "fractions.Fraction", "functools.", "itertools.",
    "operator.", "pathlib.", "pydantic.", "re.compile", "re.escape", "string.",
    "textwrap.", "types.", "typing.", "typing_extensions.", "contextlib.",
    "pytest.fixture", "pytest.mark.", "pytest.param",
)  # fmt: skip
"""
What the dotted paths of library functions start with whose call on import changes
nothing outside its result.
"""

QUIET_LIBRARY_BASES = (
    "abc.", "collections.", "contextlib.", "dataclasses.", "enum.", "typing.",
    "typing_extensions.", "pydantic.", "ast.", "string.", "json.", "threading.",
    "logging.", "argparse.", "io.", "types.", "pathlib.", "krrood.exceptions.",
    "krrood.patterns.mixin.", "krrood.patterns.role.",
)  # fmt: skip
"""
What the dotted paths of library classes start with whose subclasses are recorded
nowhere but in the class itself; those of krrood were read to make sure.
"""

SUBCLASS_LISTING = "__subclasses__"
"""
The method listing the subclasses made so far, which makes defining one an effect.
"""

SUBCLASS_HOOKS = frozenset({"__init_subclass__", "__set_name__"})
"""
The methods Python calls while a class is defined.
"""

# %% what a file does on import


@dataclass(frozen=True)
class QuietReading:
    """
    Where in the code a question about its effects is asked.
    """

    file: PurePosixPath
    """
    The file.
    """

    own_names: frozenset[str] = frozenset()
    """
    The names that hold only what the code around made itself, so changing them is
    seen by nobody else.
    """

    following: frozenset[Referent] = frozenset()
    """
    The functions and classes being read, so a cycle ends.
    """


@dataclass(frozen=True, eq=False)
class ImportEffects:
    """
    Decides which code of one commit is *quiet*: running it only makes values and binds
    names, whatever ran before it.
    """

    version: ProjectVersion
    """
    The commit.
    """

    quiet_units: dict[tuple[PurePosixPath, int], bool] = field(default_factory=dict)
    """
    The answer for each unit asked about so far, by file and first line.
    """

    quiet_definitions: dict[Referent, bool] = field(default_factory=dict)
    """
    The answer for calling each function or class asked about so far.
    """

    # units

    def is_quiet(self, unit: SourceUnit) -> bool:
        """
        :param unit: A unit of the commit other than an import.
        :return: Whether running it is quiet; for a class heading, its whole class.
        """
        key = (unit.file, unit.first_code_line)
        if key not in self.quiet_units:
            self.quiet_units[key] = all(
                self.is_quiet_statement(node, QuietReading(unit.file))
                for node in unit.nodes
            )
        return self.quiet_units[key]

    def is_quiet_statement(self, node: ast.stmt, reading: QuietReading) -> bool:
        """
        :param node: A statement run on import.
        :param reading: Where it is.
        :return: Whether running it is quiet.
        """
        match node:
            case ast.Pass():
                return True
            case ast.Expr():
                return isinstance(node.value, ast.Constant)
            case ast.FunctionDef() | ast.AsyncFunctionDef():
                return self.is_quiet_function(node, reading)
            case ast.ClassDef():
                return self.is_quiet_class(node, reading)
            case ast.Assign():
                return all(
                    self.is_own_target(target, reading) for target in node.targets
                ) and self.is_quiet_value(node.value, reading)
            case ast.AnnAssign():
                return (
                    self.is_own_target(node.target, reading)
                    and self.is_quiet_annotation(node.annotation, reading)
                    and self.is_quiet_value(node.value, reading)
                )
            case ast.TypeAlias():
                return True
            case ast.If(test=test, orelse=[]):
                return self.runs_only_as_script(test) or self.is_never_true(
                    test, reading
                )
        return False

    @staticmethod
    def runs_only_as_script(test: ast.expr) -> bool:
        """
        :param test: The condition of an ``if``.
        :return: Whether it holds only when the file is run rather than imported.
        """
        return ast.dump(test) == ast.dump(
            ast.parse('__name__ == "__main__"', mode="eval").body
        )

    def is_never_true(self, test: ast.expr, reading: QuietReading) -> bool:
        """
        :param test: The condition of an ``if``.
        :param reading: Where it is.
        :return: Whether it only holds for a type checker.
        """
        path = ParsedSource.dotted_path(test)
        return path is not None and self.version.referent(
            reading.file, path
        ) == Referent(ReferentKind.LIBRARY, None, "typing.TYPE_CHECKING")

    @staticmethod
    def is_own_target(target: ast.expr, reading: QuietReading) -> bool:
        """
        :param target: What a statement assigns to.
        :param reading: Where it is.
        :return: Whether it is a name, or a part of something only the code around
            holds.
        """
        if isinstance(target, ast.Name):
            return True
        if isinstance(target, (ast.Tuple, ast.List)):
            return all(isinstance(part, ast.Name) for part in target.elts)
        root = target
        while isinstance(root, (ast.Attribute, ast.Subscript)):
            root = root.value
        return isinstance(root, ast.Name) and root.id in reading.own_names

    def is_quiet_function(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef, reading: QuietReading
    ) -> bool:
        """
        :param node: A function definition.
        :param reading: Where it is.
        :return: Whether defining it is quiet.
        """
        return (
            all(self.is_quiet_decorator(each, reading) for each in node.decorator_list)
            and all(
                self.is_quiet_value(default, reading)
                for default in NamePlaces.evaluated_outside(node.args)
            )
            and all(
                self.is_quiet_annotation(annotation, reading)
                for annotation in NamePlaces.annotations(node)
            )
        )

    def is_quiet_class(self, node: ast.ClassDef, reading: QuietReading) -> bool:
        """
        :param node: A class definition.
        :param reading: Where it is.
        :return: Whether defining it is quiet, its base classes' hooks included.
        """
        return (
            all(self.is_quiet_decorator(each, reading) for each in node.decorator_list)
            and all(self.is_quiet_base(base, reading) for base in node.bases)
            and all(
                keyword.arg is not None
                and (
                    self.is_quiet_base(keyword.value, reading)
                    if keyword.arg == "metaclass"
                    else self.is_quiet_value(keyword.value, reading)
                )
                for keyword in node.keywords
            )
            and all(self.is_quiet_statement(member, reading) for member in node.body)
        )

    # expressions

    def is_quiet_annotation(self, node: ast.expr, reading: QuietReading) -> bool:
        """
        :param node: An annotation.
        :param reading: Where it is.
        :return: Whether evaluating it is quiet, which it is when it is never evaluated.
        """
        source = self.version.modules[reading.file].source
        return source.keeps_annotations_as_text or self.is_quiet_value(node, reading)

    def is_quiet_value(self, node: ast.expr | None, reading: QuietReading) -> bool:
        """
        :param node: An expression, ``None`` for none.
        :param reading: Where it is.
        :return: Whether evaluating it is quiet.
        """
        match node:
            case None | ast.Constant() | ast.Name() | ast.Lambda():
                return True
            case ast.Attribute():
                return self.is_quiet_attribute(node, reading)
            case ast.Call():
                return self.is_quiet_call(node, reading)
            case ast.Await() | ast.Yield() | ast.YieldFrom():
                return False
            case (
                ast.BinOp()
                | ast.BoolOp()
                | ast.UnaryOp()
                | ast.Compare()
                | ast.IfExp()
                | ast.Tuple()
                | ast.List()
                | ast.Set()
                | ast.Dict()
                | ast.Subscript()
                | ast.Slice()
                | ast.Starred()
                | ast.JoinedStr()
                | ast.FormattedValue()
                | ast.ListComp()
                | ast.SetComp()
                | ast.DictComp()
                | ast.GeneratorExp()
                | ast.NamedExpr()
            ):
                return all(
                    self.is_quiet_value(part, reading)
                    for child in ast.iter_child_nodes(node)
                    for part in self.expressions_in(child)
                )
        return False

    @staticmethod
    def expressions_in(node: ast.AST) -> Iterable[ast.expr]:
        """
        :param node: A part of an expression.
        :return: The part itself, or those of a comprehension's loop.
        """
        if isinstance(node, ast.expr):
            return (node,)
        if isinstance(node, ast.comprehension):
            return (node.iter, *node.ifs)
        return ()

    def is_quiet_attribute(self, node: ast.Attribute, reading: QuietReading) -> bool:
        """
        :param node: An attribute read.
        :param reading: Where it is.
        :return: Whether reading it runs no code of the project.
        """
        path = ParsedSource.dotted_path(node)
        if path is None:
            return self.is_quiet_value(node.value, reading)
        if not self.is_module_name(node, reading):
            return True
        referent = self.version.referent(reading.file, path)
        if referent.kind in (ReferentKind.LIBRARY, ReferentKind.BUILTIN):
            return True
        if referent.kind is not ReferentKind.DEFINITION:
            return False
        if not referent.rest:
            return True
        definition = self.definition(referent)
        return isinstance(definition, ast.ClassDef) and not any(
            isinstance(member, DefinitionNode) and member.name == referent.rest[0]
            for member in definition.body
        )

    def is_module_name(self, node: ast.expr, reading: QuietReading) -> bool:
        """
        :param node: A dotted name.
        :param reading: Where it is.
        :return: Whether its first name is looked up in the module.
        """
        root = node
        while isinstance(root, ast.Attribute):
            root = root.value
        return self.version.units_of(reading.file).places.is_module_name(root)

    def definition(self, referent: Referent) -> ast.stmt | None:
        """
        :param referent: A definition of the project.
        :return: Its statement, ``None`` when it is not found at the top of its file.
        """
        units = self.version.units_of(referent.file).by_name.get(referent.path, ())
        return units[0].nodes[0] if len(units) == 1 else None

    def is_quiet_decorator(self, node: ast.expr, reading: QuietReading) -> bool:
        """
        :param node: A decorator.
        :param reading: Where it is.
        :return: Whether applying it is quiet.
        """
        match node:
            case ast.Attribute(attr="setter" | "getter" | "deleter"):
                return True
        if isinstance(node, ast.Call):
            applied = node.func
            if not self.are_quiet_arguments(node, reading):
                return False
        else:
            applied = node
        return self.is_quiet_to_call(applied, reading)

    def are_quiet_arguments(self, node: ast.Call, reading: QuietReading) -> bool:
        """
        :param node: A call.
        :param reading: Where it is.
        :return: Whether evaluating what it is given is quiet.
        """
        return all(
            self.is_quiet_value(argument, reading)
            for argument in (
                *node.args,
                *(keyword.value for keyword in node.keywords),
            )
        )

    def is_quiet_call(self, node: ast.Call, reading: QuietReading) -> bool:
        """
        :param node: A call.
        :param reading: Where it is.
        :return: Whether it is quiet.
        """
        if not self.are_quiet_arguments(node, reading):
            return False
        match node.func:
            case ast.Attribute(
                value=ast.Call(func=ast.Name(id="super")), attr="__init_subclass__"
            ):
                return True
        return self.is_quiet_to_call(node.func, reading)

    def is_quiet_to_call(self, node: ast.expr, reading: QuietReading) -> bool:
        """
        :param node: What is called.
        :param reading: Where it is.
        :return: Whether calling it is quiet.
        """
        path = ParsedSource.dotted_path(node)
        if path is None or not self.is_module_name(node, reading):
            return False
        referent = self.version.referent(reading.file, path)
        if referent.kind is ReferentKind.BUILTIN:
            return referent.path in QUIET_BUILTINS and not referent.rest
        if referent.kind is ReferentKind.LIBRARY:
            return referent.path.startswith(QUIET_LIBRARY_CALLS)
        if referent.kind is not ReferentKind.DEFINITION or referent.rest:
            return False
        if referent in reading.following:
            return False
        if referent not in self.quiet_definitions:
            self.quiet_definitions[referent] = self.is_quiet_definition_call(
                referent, reading.following | {referent}
            )
        return self.quiet_definitions[referent]

    def is_quiet_definition_call(
        self, referent: Referent, following: frozenset[Referent]
    ) -> bool:
        """
        :param referent: A function or class of the project.
        :param following: As :attr:`QuietReading.following`.
        :return: Whether calling it is quiet.
        """
        node = self.definition(referent)
        if isinstance(node, ast.FunctionDef) and not node.decorator_list:
            return self.is_quiet_body(node, referent.file, following, ())
        if not isinstance(node, ast.ClassDef):
            return False
        reading = QuietReading(referent.file, following=following)
        makers = [
            member
            for member in node.body
            if isinstance(member, DefinitionNode)
            and member.name in ("__init__", "__new__", "__post_init__", "__call__")
        ]
        return (
            self.has_plain_bases(node, reading)
            and all(
                self.is_quiet_decorator(each, reading) for each in node.decorator_list
            )
            and all(
                isinstance(maker, ast.FunctionDef)
                and self.is_quiet_body(
                    maker, referent.file, following, tuple(maker.args.args[:1])
                )
                for maker in makers
            )
        )

    def has_plain_bases(self, node: ast.ClassDef, reading: QuietReading) -> bool:
        """
        :param node: A class of the project.
        :param reading: Where it is.
        :return: Whether making an instance runs the constructors of no other class of
            the project that is not quiet.
        """
        for base in node.bases:
            path = ParsedSource.dotted_path(
                base.value if isinstance(base, ast.Subscript) else base
            )
            if path is None:
                return False
            referent = self.version.referent(reading.file, path)
            if referent.kind is ReferentKind.BUILTIN:
                continue
            if referent.kind is ReferentKind.LIBRARY:
                if not referent.path.startswith(QUIET_LIBRARY_BASES):
                    return False
                continue
            if referent in reading.following or not self.is_quiet_definition_call(
                referent, reading.following | {referent}
            ):
                return False
        return not node.keywords

    def is_quiet_body(
        self,
        node: ast.FunctionDef,
        file: PurePosixPath,
        following: frozenset[Referent],
        given: tuple[ast.arg, ...],
    ) -> bool:
        """
        :param node: A function of the project.
        :param file: Its file.
        :param following: As :attr:`QuietReading.following`.
        :param given: Its parameters whose changes stay with the caller's new object.
        :return: Whether running its body is quiet.
        """
        own = {parameter.arg for parameter in given} | {
            target.id
            for inner in ast.walk(node)
            if isinstance(inner, (ast.Assign, ast.AnnAssign))
            and isinstance(inner.value, (ast.Dict, ast.List, ast.Set))
            for target in (
                inner.targets if isinstance(inner, ast.Assign) else [inner.target]
            )
            if isinstance(target, ast.Name)
        }
        if any(isinstance(inner, ast.Global) for inner in ast.walk(node)):
            return False
        reading = QuietReading(file, frozenset(own), following)
        return self.is_quiet_block(node.body, reading)

    def is_quiet_block(self, body: Iterable[ast.stmt], reading: QuietReading) -> bool:
        """
        :param body: The statements of a function.
        :param reading: Where they are.
        :return: Whether running them is quiet, what a function they define does when
            it is called later left aside.
        """
        for statement in body:
            match statement:
                case ast.Return(value=value) | ast.Expr(value=value):
                    quiet = self.is_quiet_value(value, reading)
                case ast.If(test=test, body=inner, orelse=other):
                    quiet = self.is_quiet_value(test, reading) and self.is_quiet_block(
                        [*inner, *other], reading
                    )
                case ast.For(iter=iterable, body=inner, orelse=other):
                    quiet = self.is_quiet_value(
                        iterable, reading
                    ) and self.is_quiet_block([*inner, *other], reading)
                case ast.Raise():
                    quiet = True
                case _:
                    quiet = self.is_quiet_statement(statement, reading)
            if not quiet:
                return False
        return True

    # base classes

    def ancestors(self, unit: SourceUnit) -> frozenset[Referent]:
        """
        :param unit: The heading of a class of the project.
        :return: Every class it derives from, at any distance, the project's ones
            followed.
        """
        found: set[Referent] = set()
        pending = [(unit.file, node) for node in unit.nodes]
        while pending:
            file, node = pending.pop()
            if not isinstance(node, ast.ClassDef):
                continue
            for base in node.bases:
                path = ParsedSource.dotted_path(
                    base.value if isinstance(base, ast.Subscript) else base
                )
                if path is None:
                    continue
                referent = self.version.referent(file, path)
                if referent in found:
                    continue
                found.add(referent)
                if referent.kind is ReferentKind.DEFINITION:
                    pending.append((referent.file, self.definition(referent)))
        return frozenset(found)

    @cached_property
    def listed_classes(self) -> frozenset[Referent]:
        """
        The project's classes whose subclasses some code of the project lists: named
        where it asks, or holding the method that asks.
        """
        found: set[Referent] = set()
        for file, module in self.version.modules.items():
            if SUBCLASS_LISTING not in module.source.text:
                continue
            for unit in self.version.units_of(file).units:
                for node in unit.nodes:
                    found |= self.classes_listed(unit, node)
        return frozenset(found)

    def classes_listed(self, unit: SourceUnit, node: ast.stmt) -> set[Referent]:
        """
        :param unit: A unit of the commit.
        :param node: One of its statements.
        :return: The classes whose subclasses it lists.
        """
        found: set[Referent] = set()
        for part in ast.walk(node):
            if not isinstance(part, ast.Attribute) or part.attr != SUBCLASS_LISTING:
                continue
            path = ParsedSource.dotted_path(part.value)
            if path is not None and path[0] not in ("cls", "self"):
                found.add(self.version.referent(unit.file, path))
            outermost = unit.key.name.partition(".")[0]
            if outermost:
                found.add(self.version.referent(unit.file, (outermost,)))
        return found

    def is_quiet_base(self, node: ast.expr, reading: QuietReading) -> bool:
        """
        :param node: A base class.
        :param reading: Where the subclass is.
        :return: Whether deriving from it only makes the subclass.
        """
        path = ParsedSource.dotted_path(
            node.value if isinstance(node, ast.Subscript) else node
        )
        if path is None:
            return False
        referent = self.version.referent(reading.file, path)
        if referent.kind is ReferentKind.BUILTIN:
            return True
        if referent.kind is ReferentKind.LIBRARY:
            return referent.path.startswith(QUIET_LIBRARY_BASES)
        if referent.kind is not ReferentKind.DEFINITION or referent.rest:
            return False
        definition = self.definition(referent)
        if not isinstance(definition, ast.ClassDef) or referent in reading.following:
            return False
        if referent in self.listed_classes:
            return False
        inner = QuietReading(referent.file, following=reading.following | {referent})
        return (
            all(self.is_quiet_base(base, inner) for base in definition.bases)
            and all(
                keyword.arg == "metaclass" and self.is_quiet_base(keyword.value, inner)
                for keyword in definition.keywords
            )
            and all(
                self.is_quiet_hook(member, inner)
                for member in definition.body
                if isinstance(member, DefinitionNode) and member.name in SUBCLASS_HOOKS
            )
        )

    def is_quiet_hook(self, member: ast.stmt, reading: QuietReading) -> bool:
        """
        :param member: A method Python calls while a subclass is defined.
        :param reading: Where it is.
        :return: Whether it changes only the subclass.
        """
        return isinstance(member, ast.FunctionDef) and self.is_quiet_body(
            member, reading.file, reading.following, tuple(member.args.args[:1])
        )
