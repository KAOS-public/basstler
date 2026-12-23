"""
A unit's code written so that two versions doing the same are equal: no layout, and
every name of the module replaced by what it refers to.
"""

from __future__ import annotations

import ast
from collections.abc import Hashable, Iterable, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import PurePosixPath

from basstler.code_catalogue.python_source import ParsedSource
from basstler.semantic_diff.local_names import LocalNames
from basstler.semantic_diff.name_places import NamePlace
from basstler.semantic_diff.project_version import (
    ProjectVersion,
    Referent,
    ReferentKind,
)
from basstler.semantic_diff.text_names import TextReach
from basstler.semantic_diff.units import FileUnits, SourceUnit, UnitKind

IGNORED_FIELDS = frozenset({"ctx", "kind", "type_comment"})
"""
The fields of a syntax tree that say nothing the rest of it does not.
"""

# %% which definition of the base is which of the head


@dataclass(frozen=True)
class DefinitionPlace:
    """
    Where a definition at the top level of a file is.
    """

    file: PurePosixPath
    """
    The file.
    """

    name: str
    """
    The name it defines.
    """


@dataclass(frozen=True)
class SuccessorMap:
    """
    What the files and definitions of one commit are in the other, those left out being
    where they were.
    """

    files: dict[PurePosixPath, PurePosixPath] = field(default_factory=dict)
    """
    The new path of each file that moved.
    """

    definitions: dict[DefinitionPlace, DefinitionPlace] = field(default_factory=dict)
    """
    The new place of each definition that moved to another file.
    """

    def followed(self, referent: Referent) -> Referent:
        """
        :param referent: What a name refers to in the one commit.
        :return: The same thing as the other commit has it.
        """
        if referent.file is None:
            return referent
        place = self.definitions.get(DefinitionPlace(referent.file, referent.path))
        if place is None or referent.kind is not ReferentKind.DEFINITION:
            file = self.files.get(referent.file, referent.file)
            path = "" if referent.kind is ReferentKind.MODULE else referent.path
            return Referent(referent.kind, file, path, referent.rest)
        return Referent(referent.kind, place.file, place.name, referent.rest)


# %% the form of a unit


@dataclass(frozen=True)
class UnitForm:
    """
    What a unit does and says, whatever its layout.
    """

    code: Hashable
    """
    Its code, without documentation and comments.
    """

    documentation: tuple[str, ...]
    """
    The strings documenting it and what is in it.
    """

    comments: tuple[str, ...]
    """
    Its comments.
    """


@dataclass(frozen=True)
class FormReader:
    """
    Writes the forms of the units of one file.
    """

    version: ProjectVersion
    """
    The commit holding the file.
    """

    file: PurePosixPath
    """
    The file.
    """

    successors: SuccessorMap = field(default_factory=SuccessorMap)
    """
    What to write definitions of the commit as, so that both commits' forms agree.
    """

    reach: TextReach | None = None
    """
    What the commit reaches through text, for also taking out the spelling of local
    variables and of arguments given by position or name; ``None`` to keep it.
    """

    @cached_property
    def variable_numbers(self) -> Mapping[int, int]:
        """
        The number of each local variable whose spelling is taken out, by the identity
        of the names reading and binding it.
        """
        if self.reach is None:
            return {}
        return {
            name: number
            for node in ast.walk(self.units.module.source.tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            for name, number in LocalNames(node).numbers.items()
        }

    @property
    def units(self) -> FileUnits:
        """
        The file's units.
        """
        return self.version.units_of(self.file)

    def form(self, unit: SourceUnit) -> UnitForm:
        """
        :param unit: A unit of the file.
        :return: Its form.
        """
        documentation: list[str] = []
        if unit.key.kind is UnitKind.CLASS and len(unit.nodes) == 1:
            code = self.heading(unit, documentation)
        else:
            code = self.written_all(unit.nodes, documentation)
        return UnitForm(code, tuple(documentation), self.units.comments_in(unit.lines))

    def heading(self, unit: SourceUnit, documentation: list[str]) -> Hashable:
        """
        :param unit: The heading of a class.
        :param documentation: Collects the class's documentation.
        :return: The heading's code.
        """
        node = unit.nodes[0]
        if unit.lines.last >= node.end_lineno:
            return self.written(node, documentation)
        if ParsedSource.is_documentation(node.body[0]):
            documentation.append(self.documented(node.body[0]))
        parts = (node.decorator_list, node.type_params, node.bases, node.keywords)
        return (
            node.name,
            *(self.written_all(tuple(part), documentation) for part in parts),
        )

    @staticmethod
    def documented(statement: ast.Expr) -> str:
        """
        :param statement: A bare string.
        :return: Its text without the indentation of the code around it.
        """
        first, *rest = statement.value.value.split("\n")
        margin = min(
            (len(line) - len(line.lstrip()) for line in rest if line.strip()), default=0
        )
        return "\n".join(
            (first, *(line[margin:] if line.strip() else "" for line in rest))
        )

    def written_all(
        self, nodes: Iterable[ast.AST], documentation: list[str]
    ) -> tuple[Hashable, ...]:
        """
        :param nodes: Parts of the source next to each other.
        :param documentation: Collects the documentation among and in them.
        :return: The form of each other part.
        """
        written: list[Hashable] = []
        for node in nodes:
            if isinstance(node, ast.stmt) and ParsedSource.is_documentation(node):
                documentation.append(self.documented(node))
                continue
            written.append(self.written(node, documentation))
        return tuple(written)

    def written(self, node: object, documentation: list[str]) -> Hashable:
        """
        :param node: A part of a syntax tree.
        :param documentation: Collects the documentation in it.
        :return: Its form.
        """
        match node:
            case ast.Name() | ast.Attribute():
                return self.written_name(node, documentation)
            case ast.Call() if (parameters := self.parameters_given(node)) is not None:
                return (
                    "call",
                    self.written(node.func, documentation),
                    *(
                        (name, self.written(value, documentation))
                        for name, value in parameters
                    ),
                )
            case ast.Constant():
                return ("constant", type(node.value).__name__, repr(node.value))
            case ast.Global():
                return ("global", self.own_file, tuple(node.names))
            case ast.ImportFrom(level=level) if level:
                return (
                    "import",
                    self.own_file,
                    level,
                    node.module,
                    self.written_all(node.names, documentation),
                )
            case ast.AST():
                return (
                    type(node).__name__,
                    *(
                        self.written(value, documentation)
                        for name, value in ast.iter_fields(node)
                        if name not in IGNORED_FIELDS
                    ),
                )
            case list():
                return (
                    self.written_all(node, documentation)
                    if all(isinstance(part, ast.AST) for part in node)
                    else tuple(self.written(part, documentation) for part in node)
                )
        return node

    @property
    def own_file(self) -> str:
        """
        The file, as the other commit has it.
        """
        return self.successors.files.get(self.file, self.file).as_posix()

    def written_name(
        self, node: ast.Name | ast.Attribute, documentation: list[str]
    ) -> Hashable:
        """
        :param node: A name, or an attribute of something.
        :param documentation: Collects the documentation in it.
        :return: What it refers to when its module decides that, else its form as
            written.
        """
        if id(node) in self.variable_numbers:
            return ("variable", self.variable_numbers[id(node)])
        referent = self.referent(node)
        if referent is not None:
            return self.successors.followed(referent)
        if isinstance(node, ast.Attribute):
            return ("attribute", self.written(node.value, documentation), node.attr)
        if self.units.places.places[id(node)] is NamePlace.CLASS:
            outside = self.version.referent(self.file, (node.id,))
            is_only_in_class = isinstance(node.ctx, ast.Store) or (
                outside.kind is ReferentKind.VARIABLE
                and self.version.lacks(self.file, node.id)
            )
            if is_only_in_class:
                return ("class name", node.id)
            return ("class name", node.id, self.successors.followed(outside))
        return ("name", node.id)

    def referent(self, node: ast.Name | ast.Attribute) -> Referent | None:
        """
        :param node: A name, or an attribute of something.
        :return: What it refers to, ``None`` when it is or starts with a name of a
            function or class.
        """
        path = ParsedSource.dotted_path(node)
        if path is None:
            return None
        root: ast.expr = node
        while isinstance(root, ast.Attribute):
            root = root.value
        if not self.units.places.is_module_name(root):
            return None
        return self.version.referent(self.file, path)

    def parameters_given(self, node: ast.Call) -> list[tuple[str, ast.expr]] | None:
        """
        :param node: A call.
        :return: The parameter each argument is for, in the order they are evaluated;
            ``None`` unless a plain function of the project is called, no code reaches
            it as text, and :attr:`reach` is given.
        """
        if self.reach is None or not isinstance(node.func, (ast.Name, ast.Attribute)):
            return None
        referent = self.referent(node.func)
        if (
            referent is None
            or referent.kind is not ReferentKind.DEFINITION
            or referent.rest
            or self.reach.any_reached([referent.path])
        ):
            return None
        units = self.version.units_of(referent.file).by_name.get(referent.path, ())
        function = units[0].nodes[0] if len(units) == 1 else None
        if not isinstance(function, ast.FunctionDef) or function.decorator_list:
            return None
        names = [parameter.arg for parameter in function.args.args]
        if (
            function.args.posonlyargs
            or function.args.vararg
            or function.args.kwarg
            or len(node.args) > len(names)
            or any(isinstance(argument, ast.Starred) for argument in node.args)
            or any(keyword.arg is None for keyword in node.keywords)
        ):
            return None
        return [
            *zip(names, node.args, strict=False),
            *((keyword.arg, keyword.value) for keyword in node.keywords),
        ]
