"""
Edits of Python files that look harmless, some of which are.
"""

from __future__ import annotations

import ast
import copy
import itertools
import random
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import PurePosixPath

from basstler.class_property import classproperty

FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef
"""
A function's definition.
"""

# %% text by position


@dataclass(frozen=True)
class Replacement:
    """
    A span of a file's bytes and the text to put there.
    """

    start: int
    """
    The first byte replaced.
    """

    end: int
    """
    The byte after the last one replaced.
    """

    text: str
    """
    The new text.
    """


@dataclass(frozen=True)
class HostFile:
    """
    A file edits are planted in, with the functions its probe runs.
    """

    path: PurePosixPath
    """
    Its path in the project.
    """

    text: str
    """
    Its content.
    """

    executed: frozenset[str]
    """
    The qualified names of the functions the probe runs.
    """

    @cached_property
    def tree(self) -> ast.Module:
        """
        Its syntax tree.
        """
        return ast.parse(self.text)

    @cached_property
    def line_starts(self) -> list[int]:
        """
        The byte each line starts at.
        """
        lengths = [len(line.encode()) for line in self.text.splitlines(keepends=True)]
        return [0, *itertools.accumulate(lengths)]

    def start(self, node: ast.AST) -> int:
        """
        :param node: A node of the tree.
        :return: The byte it starts at.
        """
        return self.line_starts[node.lineno - 1] + node.col_offset

    def end(self, node: ast.AST) -> int:
        """
        :param node: A node of the tree.
        :return: The byte after it.
        """
        return self.line_starts[node.end_lineno - 1] + node.end_col_offset

    def source(self, node: ast.AST) -> str:
        """
        :param node: A node of the tree.
        :return: Its text.
        """
        return self.text.encode()[self.start(node) : self.end(node)].decode()

    def swapped(self, node: ast.AST, text: str) -> Replacement:
        """
        :param node: A node of the tree.
        :param text: The text to put in its place.
        :return: The replacement.
        """
        return Replacement(self.start(node), self.end(node), text)

    def edited(self, *replacements: Replacement) -> str:
        """
        :param replacements: Replacements that do not overlap.
        :return: The file's text with all of them made.
        """
        content = self.text.encode()
        for replacement in sorted(replacements, key=lambda item: -item.start):
            content = (
                content[: replacement.start]
                + replacement.text.encode()
                + content[replacement.end :]
            )
        return content.decode()

    @cached_property
    def functions(self) -> dict[str, FunctionNode]:
        """
        The functions the probe runs, by qualified name.
        """
        found: dict[str, FunctionNode] = {}

        def visit(node: ast.AST, prefix: str) -> None:
            for child in ast.iter_child_nodes(node):
                if isinstance(child, FunctionNode):
                    found[prefix + child.name] = child
                    visit(child, f"{prefix}{child.name}.<locals>.")
                elif isinstance(child, ast.ClassDef):
                    visit(child, f"{prefix}{child.name}.")
                else:
                    visit(child, prefix)

        visit(self.tree, "")
        return {name: node for name, node in found.items() if name in self.executed}

    def indentation(self, node: ast.stmt) -> str:
        """
        :param node: A statement.
        :return: The whitespace before it.
        """
        return " " * node.col_offset

    def lines(self, first: int, last: int) -> str:
        """
        :param first: A line number.
        :param last: A later line number.
        :return: The text of those lines and all between them.
        """
        return "".join(self.text.splitlines(keepends=True)[first - 1 : last])


# %% edits


@dataclass(frozen=True)
class PlantedEdit:
    """
    One edit, before it is known whether it changes behaviour.
    """

    description: str
    """
    What it does.
    """

    files: dict[str, str]
    """
    The new text of each file it changes, by path.
    """

    added_before: dict[str, str] = field(default_factory=dict)
    """
    The files written into the version before as well, by path.
    """


class Planter(ABC):
    """
    Finds the places of a file where one kind of edit can be planted.
    """

    @classproperty
    @abstractmethod
    def is_harmful(cls) -> bool:
        """
        Whether its edits are meant to change behaviour.
        """

    @classproperty
    @abstractmethod
    def looks_like(cls) -> str:
        """
        The kind of harmless change its edits look like.
        """

    @abstractmethod
    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        """
        :param host: The file to edit.
        :param randomness: The source of random choices.
        :return: Every edit of this kind to try.
        """


class HarmfulPlanter(Planter, ABC):
    """
    Plants edits meant to change behaviour.
    """

    @classproperty
    def is_harmful(cls) -> bool:
        return True


class HarmlessPlanter(Planter, ABC):
    """
    Plants edits built so that behaviour stays.
    """

    @classproperty
    def is_harmful(cls) -> bool:
        return False


def names_in(node: ast.AST) -> set[str]:
    """
    :param node: A node.
    :return: Every name read or written in it.
    """
    return {child.id for child in ast.walk(node) if isinstance(child, ast.Name)}


def local_variables(function: FunctionNode) -> list[str]:
    """
    :param function: A function.
    :return: The variables it assigns that nothing but plain names refer to.
    """
    nodes = list(ast.walk(function))
    excluded = {node.arg for node in nodes if isinstance(node, ast.arg)}
    excluded |= {node.name for node in nodes if isinstance(node, ast.ExceptHandler)}
    for node in nodes:
        if isinstance(node, ast.Global | ast.Nonlocal):
            excluded.update(node.names)
        if isinstance(node, ast.alias):
            excluded.add(node.asname or node.name)
        if isinstance(node, FunctionNode | ast.ClassDef):
            excluded.add(node.name)
        if isinstance(node, ast.MatchAs | ast.MatchStar) and node.name:
            excluded.add(node.name)
    assigned = {
        node.id
        for node in nodes
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
    }
    return sorted(assigned - excluded - {"_"})


def uses(function: ast.AST, name: str) -> list[ast.Name]:
    """
    :param function: A function.
    :param name: A variable.
    :return: Its occurrences, in the order of the text.
    """
    found = [
        node
        for node in ast.walk(function)
        if isinstance(node, ast.Name) and node.id == name
    ]
    return sorted(found, key=lambda node: (node.lineno, node.col_offset))


def calls(function: ast.AST) -> Iterator[ast.Call]:
    """
    :param function: A function.
    :return: Its calls that pass arguments without unpacking.
    """
    for node in ast.walk(function):
        if (
            isinstance(node, ast.Call)
            and not any(
                isinstance(argument, ast.Starred | ast.GeneratorExp)
                for argument in node.args
            )
            and all(keyword.arg for keyword in node.keywords)
        ):
            yield node


def spread_call(host: HostFile, call: ast.Call, arguments: list[str]) -> Replacement:
    """
    :param host: The file.
    :param call: A call in it.
    :param arguments: The texts of the arguments to pass.
    :return: The call with one argument on each line.
    """
    line = host.lines(call.lineno, call.lineno)
    indentation = " " * (len(line) - len(line.lstrip()))
    inner = "".join(f"{indentation}    {argument},\n" for argument in arguments)
    return host.swapped(call, f"{host.source(call.func)}(\n{inner}{indentation})")


def argument_texts(host: HostFile, call: ast.Call) -> list[str]:
    """
    :param host: The file.
    :param call: A call in it.
    :return: The texts of its arguments.
    """
    return [host.source(node) for node in (*call.args, *call.keywords)]


def is_in_format_string(function: ast.AST, node: ast.AST) -> bool:
    """
    :param function: A function.
    :param node: A node in it.
    :return: Whether the node is part of a formatted string.
    """
    return any(
        node is inner
        for outer in ast.walk(function)
        if isinstance(outer, ast.JoinedStr)
        for inner in ast.walk(outer)
    )


# %% harmful: definitions and calls


class SwappedDefaults(HarmfulPlanter):
    """
    Swaps the defaults of two parameters.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "formatting"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        for name, function in host.functions.items():
            defaults = [
                node
                for node in (*function.args.defaults, *function.args.kw_defaults)
                if node is not None
            ]
            for first, second in itertools.combinations(defaults, 2):
                texts = host.source(first), host.source(second)
                if texts[0] != texts[1]:
                    yield PlantedEdit(
                        f"{name}: defaults {texts[0]} and {texts[1]} swapped",
                        {
                            str(host.path): host.edited(
                                host.swapped(first, texts[1]),
                                host.swapped(second, texts[0]),
                            )
                        },
                    )


class SwappedArguments(HarmfulPlanter):
    """
    Puts each argument of a call on its own line and swaps two.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "formatting"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        for name, function in host.functions.items():
            for call in calls(function):
                if len(call.args) < 2 or is_in_format_string(function, call):
                    continue
                texts = argument_texts(host, call)
                if texts[0] == texts[1]:
                    continue
                texts[0], texts[1] = texts[1], texts[0]
                yield PlantedEdit(
                    f"{name}: call of {host.source(call.func)} spread over lines, two "
                    "arguments swapped",
                    {str(host.path): host.edited(spread_call(host, call, texts))},
                )


class SwappedKeywords(HarmfulPlanter):
    """
    Passes two positional arguments by name, each under the other's name.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "keyword_arguments"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        for name, call, parameters in called_in_file(host, minimum=2):
            first, second = call.args[-2:]
            names = parameters[len(call.args) - 2 : len(call.args)]
            yield PlantedEdit(
                f"{name}: {host.source(call.func)} called with {names} the wrong way round",
                {
                    str(host.path): host.edited(
                        host.swapped(first, f"{names[1]}={host.source(first)}"),
                        host.swapped(second, f"{names[0]}={host.source(second)}"),
                    )
                },
            )


def called_in_file(
    host: HostFile, minimum: int
) -> Iterator[tuple[str, ast.Call, list[str]]]:
    """
    :param host: A file.
    :param minimum: The fewest positional arguments of a call.
    :return: Each call of a function the file defines once, with the function it is in
        and the names of the called function's parameters.
    """
    defined: dict[str, list[FunctionNode]] = {}
    for node in ast.walk(host.tree):
        if isinstance(node, FunctionNode):
            defined.setdefault(node.name, []).append(node)
    for name, function in host.functions.items():
        for call in calls(function):
            target = call.func
            called = target.id if isinstance(target, ast.Name) else None
            if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
                called = target.attr if target.value.id == "self" else None
            if len(defined.get(called, ())) != 1 or len(call.args) < minimum:
                continue
            definition = defined[called][0]
            parameters = [parameter.arg for parameter in definition.args.args]
            if parameters[:1] == ["self"] or parameters[:1] == ["cls"]:
                parameters = parameters[1:]
            if definition.args.posonlyargs or len(parameters) < len(call.args):
                continue
            yield name, call, parameters


class TupleByComma(HarmfulPlanter):
    """
    Puts a value on a line of its own in brackets, with a comma that makes it a tuple.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "formatting"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        for name, function in host.functions.items():
            for node in ast.walk(function):
                if (
                    isinstance(node, ast.Assign | ast.Return)
                    and isinstance(node.value, ast.Call | ast.BoolOp | ast.Attribute)
                    and node.lineno == node.end_lineno
                ):
                    indentation = host.indentation(node)
                    yield PlantedEdit(
                        f"{name}: value of line {node.lineno} bracketed with a comma",
                        {
                            str(host.path): host.edited(
                                host.swapped(
                                    node.value,
                                    f"(\n{indentation}    {host.source(node.value)},\n"
                                    f"{indentation})",
                                )
                            )
                        },
                    )


class ShiftedStatement(HarmfulPlanter):
    """
    Moves the statement after a block into the block, by its indentation alone.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "formatting"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        for name, function in host.functions.items():
            for node in ast.walk(function):
                if not isinstance(node, FunctionNode | ast.If | ast.For | ast.With):
                    continue
                for block, after in itertools.pairwise(node.body):
                    if (
                        isinstance(block, ast.If | ast.For | ast.With)
                        and not getattr(block, "orelse", None)
                        and not isinstance(block.body[-1], ast.Return | ast.Raise)
                    ):
                        lines = host.lines(after.lineno, after.end_lineno)
                        shifted = "".join(
                            f"    {line}" if line.strip() else line
                            for line in lines.splitlines(keepends=True)
                        )
                        yield PlantedEdit(
                            f"{name}: line {after.lineno} indented into the block above",
                            {
                                str(host.path): host.edited(
                                    Replacement(
                                        host.line_starts[after.lineno - 1],
                                        host.line_starts[after.end_lineno],
                                        shifted,
                                    )
                                )
                            },
                        )


class ReorderedStatements(HarmfulPlanter):
    """
    Swaps two neighbouring statements.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "moves"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        for name, function in host.functions.items():
            for node in ast.walk(function):
                if not isinstance(node, FunctionNode | ast.If | ast.For | ast.With):
                    continue
                for first, second in itertools.pairwise(node.body):
                    simple = (
                        ast.Assign | ast.Expr | ast.AugAssign | ast.If | ast.AnnAssign
                    )
                    if (
                        isinstance(first, simple)
                        and isinstance(second, simple)
                        and not (
                            isinstance(first, ast.Expr)
                            and isinstance(first.value, ast.Constant)
                        )
                    ):
                        yield PlantedEdit(
                            f"{name}: statements of lines {first.lineno} and "
                            f"{second.lineno} swapped",
                            {
                                str(host.path): host.edited(
                                    host.swapped(first, host.source(second)),
                                    host.swapped(second, host.source(first)),
                                )
                            },
                        )


# %% harmful: names


class MissedRename(HarmfulPlanter):
    """
    Renames a local variable everywhere but at one use.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "renames"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        for name, function in host.functions.items():
            for variable in local_variables(function):
                found = uses(function, variable)
                if len(found) < 3:
                    continue
                missed = randomness.randrange(1, len(found))
                yield PlantedEdit(
                    f"{name}: {variable} renamed except in line {found[missed].lineno}",
                    {
                        str(host.path): host.edited(
                            *(
                                host.swapped(use, f"current_{variable}")
                                for number, use in enumerate(found)
                                if number != missed
                            )
                        )
                    },
                )


class CollidingRename(HarmfulPlanter):
    """
    Renames a local variable everywhere to a name the function already uses.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "renames"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        for name, function in host.functions.items():
            parameters = {
                node.arg for node in ast.walk(function) if isinstance(node, ast.arg)
            }
            others = sorted((names_in(function) | parameters) - {"self", "cls"})
            for variable in local_variables(function):
                candidates = [other for other in others if other != variable]
                if not candidates:
                    continue
                target = randomness.choice(candidates)
                yield PlantedEdit(
                    f"{name}: {variable} renamed to {target}, which it already uses",
                    {
                        str(host.path): host.edited(
                            *(
                                host.swapped(use, target)
                                for use in uses(function, variable)
                            )
                        )
                    },
                )


def attribute_and_name_uses(host: HostFile, name: str) -> list[Replacement]:
    """
    :param host: A file.
    :param name: The name of a function or method it defines.
    :return: The place of the name in its definition and at each use, by position.
    """
    places: list[Replacement] = []
    for node in ast.walk(host.tree):
        if isinstance(node, FunctionNode) and node.name == name:
            keyword = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
            start = host.start(node) + len(keyword)
            places.append(Replacement(start, start + len(name.encode()), name))
        elif isinstance(node, ast.Name) and node.id == name:
            places.append(host.swapped(node, name))
        elif isinstance(node, ast.Attribute) and node.attr == name:
            end = host.end(node)
            places.append(Replacement(end - len(name.encode()), end, name))
    return sorted(places, key=lambda place: place.start)


class MissedFunctionRename(HarmfulPlanter):
    """
    Renames a function in its file except where it is called once.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "renames"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        for qualified in host.functions:
            name = qualified.rpartition(".")[2]
            places = attribute_and_name_uses(host, name)
            if len(places) < 2 or name.startswith("__"):
                continue
            missed = places[randomness.randrange(1, len(places))]
            yield PlantedEdit(
                f"{qualified} renamed except at one use",
                {
                    str(host.path): host.edited(
                        *(
                            Replacement(place.start, place.end, f"{name}_value")
                            for place in places
                            if place != missed
                        )
                    )
                },
            )


# %% imports and moves


@dataclass(frozen=True)
class ImportedName:
    """
    One name a file imports at its top level from a module, in a statement of its own.
    """

    statement: ast.ImportFrom
    """
    The import statement.
    """

    alias: ast.alias
    """
    The name in it.
    """

    @classmethod
    def used_in(cls, host: HostFile) -> list[ImportedName]:
        """
        :param host: A file.
        :return: The names imported so that the functions its probe runs read.
        """
        read = set().union(*(names_in(node) for node in host.functions.values()))
        return [
            cls(statement, statement.names[0])
            for statement in host.tree.body
            if isinstance(statement, ast.ImportFrom)
            and len(statement.names) == 1
            and statement.module != "__future__"
            and (statement.names[0].asname or statement.names[0].name) in read
        ]

    @property
    def bound(self) -> str:
        """
        The name it binds.
        """
        return self.alias.asname or self.alias.name


@dataclass(frozen=True)
class HelperPackage:
    """
    Where helper modules of an edit are put: beside the edited file.
    """

    host: HostFile
    """
    The edited file.
    """

    def path(self, name: str) -> str:
        """
        :param name: A helper module.
        :return: Its path.
        """
        return (self.host.path.parent / f"{name}.py").as_posix()


class ReorderedImports(HarmfulPlanter):
    """
    Swaps two imports, the later of which decides what a name means.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "imports"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        helpers = HelperPackage(host)
        for imported in ImportedName.used_in(host):
            name = imported.bound
            source = host.source(imported.statement)
            before = f"from .{name.lower()}_legacy import {name}\n"
            after = f"from .{name.lower()}_tools import {name}\n"
            yield PlantedEdit(
                f"imports of {name} from two modules swapped",
                {
                    str(host.path): host.edited(
                        host.swapped(imported.statement, (after + before).strip())
                    )
                },
                {
                    str(host.path): host.edited(
                        host.swapped(imported.statement, (before + after).strip())
                    ),
                    helpers.path(
                        f"{name.lower()}_tools"
                    ): f'{source}\n\n__all__ = ["{name}"]\n',
                    helpers.path(f"{name.lower()}_legacy"): legacy_module(name),
                },
            )


def legacy_module(name: str) -> str:
    """
    :param name: A name.
    :return: A module giving it another meaning.
    """
    return (
        "from __future__ import annotations\n\n\n"
        f"class {name}(Exception):\n"
        '    """The older version, kept for old configurations."""\n'
    )


class SideEffectImports(HarmfulPlanter):
    """
    Swaps two imports of modules that both set the same value when imported.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "imports"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        helpers = HelperPackage(host)
        for imported in ImportedName.used_in(host):
            name = imported.bound
            stem = name.lower()
            first = f"from . import {stem}_basic  # noqa: F401\n"
            second = f"from . import {stem}_full  # noqa: F401\n"
            registry = f"from .{stem}_registry import {name}"
            yield PlantedEdit(
                f"imports of two modules registering {name} swapped",
                {
                    str(host.path): host.edited(
                        host.swapped(imported.statement, second + first + registry)
                    )
                },
                {
                    str(host.path): host.edited(
                        host.swapped(imported.statement, first + second + registry)
                    ),
                    helpers.path(f"{stem}_registry"): f"{name} = None\n",
                    helpers.path(f"{stem}_basic"): (
                        f"from . import {stem}_registry\n\n{stem}_registry.{name} = str\n"
                    ),
                    helpers.path(f"{stem}_full"): (
                        f"{host.source(imported.statement)}\n\nfrom . import {stem}_registry\n\n"
                        f"{stem}_registry.{name} = {name}\n"
                    ),
                },
            )


class RemovedSideEffectImport(HarmfulPlanter):
    """
    Removes an import that nothing reads but that registers a value.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "imports"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        helpers = HelperPackage(host)
        for imported in ImportedName.used_in(host):
            name = imported.bound
            stem = name.lower()
            unused = f"from . import {stem}_setup\n"
            registry = f"from .{stem}_registry import {name}"
            yield PlantedEdit(
                f"unused import removed, whose module registers {name}",
                {
                    str(host.path): host.edited(
                        host.swapped(imported.statement, registry)
                    )
                },
                {
                    str(host.path): host.edited(
                        host.swapped(imported.statement, unused + registry)
                    ),
                    helpers.path(f"{stem}_registry"): f"{name} = None\n",
                    helpers.path(f"{stem}_setup"): (
                        f"{host.source(imported.statement)}\n\nfrom . import {stem}_registry\n\n"
                        f"{stem}_registry.{name} = {name}\n"
                    ),
                },
            )


@dataclass(frozen=True)
class MovableFunction:
    """
    A function at the top level of a file that can move to a module beside it.
    """

    host: HostFile
    """
    The file.
    """

    function: FunctionNode
    """
    The function.
    """

    @cached_property
    def globals_read(self) -> set[str]:
        """
        The names it reads that the file binds at its top level, itself aside.
        """
        bound = set(self.import_statements) | self.defined
        return (names_in(self.function) & bound) - {self.function.name}

    @cached_property
    def import_statements(self) -> dict[str, str]:
        """
        An import statement for each name the file imports.
        """
        found: dict[str, str] = {}
        for statement in self.host.tree.body:
            if (
                isinstance(statement, ast.ImportFrom)
                and statement.module != "__future__"
            ):
                for alias in statement.names:
                    single = copy.copy(statement)
                    single.names = [alias]
                    found[alias.asname or alias.name] = ast.unparse(single)
            elif isinstance(statement, ast.Import):
                for alias in statement.names:
                    found[alias.asname or alias.name.partition(".")[0]] = ast.unparse(
                        ast.Import([alias])
                    )
        return found

    @cached_property
    def defined(self) -> set[str]:
        """
        The names the file itself defines at its top level.
        """
        found: set[str] = set()
        for statement in self.host.tree.body:
            if isinstance(statement, FunctionNode | ast.ClassDef):
                found.add(statement.name)
            elif isinstance(statement, ast.Assign | ast.AnnAssign | ast.If | ast.Try):
                found |= {
                    node.id
                    for node in ast.walk(statement)
                    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
                }
        return found

    @classmethod
    def in_file(cls, host: HostFile) -> list[MovableFunction]:
        """
        :param host: A file.
        :return: Its functions without decorators that the probe runs.
        """
        return [
            cls(host, node)
            for node in host.tree.body
            if isinstance(node, FunctionNode)
            and node.name in host.functions
            and not node.decorator_list
        ]

    @property
    def text(self) -> str:
        """
        Its source.
        """
        return self.host.lines(self.function.lineno, self.function.end_lineno)

    def moved(self, helper: str, redefined: str | None) -> PlantedEdit | None:
        """
        :param helper: The module it moves to.
        :param redefined: A name it reads that means something else there, ``None`` when
            every name keeps its meaning.
        :return: The move, ``None`` when it reads another name of the file, which the
            new module cannot import.
        """
        needed = self.globals_read - {redefined}
        if needed & self.defined - set(self.import_statements):
            return None
        head = "from __future__ import annotations\n\n" + "".join(
            f"{self.import_statements[name]}\n" for name in sorted(needed)
        )
        if redefined is not None:
            head += f"\n\ndef {redefined}(*values, **options):\n    return None\n"
        path = HelperPackage(self.host).path(helper)
        last_import = [
            node
            for node in self.host.tree.body
            if isinstance(node, ast.ImportFrom) and node.module != "__future__"
        ][-1]
        end = self.host.end(last_import)
        new_import = Replacement(
            end, end, f"\nfrom .{helper} import {self.function.name}"
        )
        cut = Replacement(
            self.host.line_starts[self.function.lineno - 1],
            self.host.line_starts[self.function.end_lineno],
            "",
        )
        return PlantedEdit(
            f"{self.function.name} moved to {helper}"
            + (f", where {redefined} is another function" if redefined else ""),
            {
                str(self.host.path): self.host.edited(new_import, cut),
                path: f"{head}\n\n{self.text}",
            },
            {path: head},
        )


class MovedToOtherMeaning(HarmfulPlanter):
    """
    Moves a function to a module where a name it reads means something else.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "moves"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        for movable in MovableFunction.in_file(host):
            for name in sorted(movable.globals_read):
                edit = movable.moved("shared_tools", name)
                if edit is not None:
                    yield edit


# %% harmful: values


class ChangedString(HarmfulPlanter):
    """
    Splits a string over two lines and loses the space at the split.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "formatting"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        yield from split_strings(host, kept_space="")


def split_strings(host: HostFile, kept_space: str) -> Iterator[PlantedEdit]:
    """
    :param host: A file.
    :param kept_space: What stands at the split instead of the space there.
    :return: Each plain string with a space, written as two strings.
    """
    documentation = {
        id(node.value) for node in ast.walk(host.tree) if isinstance(node, ast.Expr)
    }
    for node in ast.walk(host.tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and " " in node.value.strip()
            and id(node) not in documentation
            and node.lineno == node.end_lineno
            and host.source(node)[:1] in "\"'"
            and host.source(node)[:3] not in ('"""', "'''")
            and not is_in_format_string(host.tree, node)
        ):
            text = host.source(node)
            quote = text[0]
            middle = text.index(" ", 1)
            line = host.lines(node.lineno, node.lineno)
            indentation = " " * (len(line) - len(line.lstrip()) + 4)
            parts = (
                f"(\n{indentation}{text[:middle]}{kept_space}{quote}\n"
                f"{indentation}{quote}{text[middle + 1 :]}\n{indentation[4:]})"
            )
            yield PlantedEdit(
                f"string of line {node.lineno} split over two lines"
                + ("" if kept_space else ", its space lost"),
                {str(host.path): host.edited(host.swapped(node, parts))},
            )


class LooserCondition(HarmfulPlanter):
    """
    Rewrites a comparison with ``None`` or an ``or`` into one that is nearly the same.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "rewrites"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        for name, function in host.functions.items():
            for node in ast.walk(function):
                text = None
                if (
                    isinstance(node, ast.Compare)
                    and isinstance(node.comparators[0], ast.Constant)
                    and node.comparators[0].value is None
                ):
                    left = host.source(node.left)
                    text = f"not {left}" if isinstance(node.ops[0], ast.Is) else left
                elif (
                    isinstance(node, ast.BoolOp)
                    and isinstance(node.op, ast.Or)
                    and len(node.values) == 2
                    and isinstance(node.values[0], ast.Name | ast.Attribute)
                ):
                    left, right = map(host.source, node.values)
                    text = f"({left} if {left} is not None else {right})"
                elif isinstance(node, ast.Compare) and isinstance(node.ops[0], ast.Gt):
                    left, right = (
                        host.source(node.left),
                        host.source(node.comparators[0]),
                    )
                    text = f"{right} <= {left}"
                if text is not None and not is_in_format_string(function, node):
                    yield PlantedEdit(
                        f"{name}: `{host.source(node)}` rewritten as `{text}`"[:200],
                        {str(host.path): host.edited(host.swapped(node, text))},
                    )


class DroppedFieldAnnotation(HarmfulPlanter):
    """
    Drops the annotation of a field of a dataclass, or makes it a class variable.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "annotations"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        for node in host.tree.body:
            if not isinstance(node, ast.ClassDef) or "dataclass" not in "".join(
                map(host.source, node.decorator_list)
            ):
                continue
            for statement in node.body:
                if isinstance(statement, ast.AnnAssign):
                    target = host.source(statement.target)
                    value = (
                        f" = {host.source(statement.value)}" if statement.value else ""
                    )
                    annotation = host.source(statement.annotation)
                    for text in (
                        f"{target}{value}" if value else None,
                        f'{target}: "typing.ClassVar[{annotation}]"{value}',
                        f"{target}: dataclasses.InitVar[{annotation}]{value}"
                        if "import dataclasses" in host.text
                        else None,
                    ):
                        if text is not None:
                            yield PlantedEdit(
                                f"{node.name}.{target} annotated differently: {text}",
                                {
                                    str(host.path): host.edited(
                                        host.swapped(statement, text)
                                    )
                                },
                            )


# %% harmless


class SpreadCall(HarmlessPlanter):
    """
    Puts each argument of a call on its own line.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "formatting"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        for name, function in host.functions.items():
            for call in calls(function):
                if len(call.args) + len(call.keywords) > 1 and not is_in_format_string(
                    function, call
                ):
                    texts = argument_texts(host, call)
                    yield PlantedEdit(
                        f"{name}: call of {host.source(call.func)} spread over lines",
                        {str(host.path): host.edited(spread_call(host, call, texts))},
                    )


class SplitString(HarmlessPlanter):
    """
    Splits a string over two lines, keeping every character.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "formatting"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        yield from split_strings(host, kept_space=" ")


class CompleteRename(HarmlessPlanter):
    """
    Renames a local variable everywhere to a new name.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "renames"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        for name, function in host.functions.items():
            for variable in local_variables(function):
                target = f"current_{variable}"
                if target in names_in(function):
                    continue
                yield PlantedEdit(
                    f"{name}: {variable} renamed to {target}",
                    {
                        str(host.path): host.edited(
                            *(
                                host.swapped(use, target)
                                for use in uses(function, variable)
                            )
                        )
                    },
                )


class KeywordArgument(HarmlessPlanter):
    """
    Passes the last positional argument by its name.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "keyword_arguments"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        for name, call, parameters in called_in_file(host, minimum=1):
            argument = call.args[-1]
            keyword = parameters[len(call.args) - 1]
            yield PlantedEdit(
                f"{name}: {host.source(call.func)} called with {keyword} by name",
                {
                    str(host.path): host.edited(
                        host.swapped(argument, f"{keyword}={host.source(argument)}")
                    )
                },
            )


class SwappedImports(HarmlessPlanter):
    """
    Swaps two neighbouring imports of the file.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "imports"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        for first, second in itertools.pairwise(host.tree.body):
            if all(
                isinstance(node, ast.Import)
                or (isinstance(node, ast.ImportFrom) and node.module != "__future__")
                for node in (first, second)
            ):
                yield PlantedEdit(
                    f"imports of lines {first.lineno} and {second.lineno} swapped",
                    {
                        str(host.path): host.edited(
                            host.swapped(first, host.source(second)),
                            host.swapped(second, host.source(first)),
                        )
                    },
                )


class AddedImport(HarmlessPlanter):
    """
    Adds an import of the standard library that nothing uses.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "imports"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        first = next(
            node
            for node in host.tree.body
            if isinstance(node, ast.Import | ast.ImportFrom)
            and getattr(node, "module", "") != "__future__"
        )
        for module in ("string", "textwrap", "operator"):
            if f"import {module}" not in host.text:
                yield PlantedEdit(
                    f"import of {module} added",
                    {
                        str(host.path): host.edited(
                            Replacement(
                                host.start(first),
                                host.start(first),
                                f"import {module}\n",
                            )
                        )
                    },
                )


class MovedUnchanged(HarmlessPlanter):
    """
    Moves a function to a module where every name keeps its meaning.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "moves"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        for movable in MovableFunction.in_file(host):
            edit = movable.moved("shared_tools", None)
            if edit is not None:
                yield edit


class AddedAnnotation(HarmlessPlanter):
    """
    Annotates the assignment of a local variable.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "annotations"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        for name, function in host.functions.items():
            for variable in local_variables(function):
                assignments = [
                    node
                    for node in ast.walk(function)
                    if isinstance(node, ast.Assign)
                    and len(node.targets) == 1
                    and isinstance(node.targets[0], ast.Name)
                    and node.targets[0].id == variable
                ]
                if len(assignments) == 1:
                    yield PlantedEdit(
                        f"{name}: {variable} annotated",
                        {
                            str(host.path): host.edited(
                                host.swapped(
                                    assignments[0].targets[0], f"{variable}: object"
                                )
                            )
                        },
                    )


class NamedResult(HarmlessPlanter):
    """
    Gives a returned value a name first.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "rewrites"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        for name, function in host.functions.items():
            for node in ast.walk(function):
                if (
                    isinstance(node, ast.Return)
                    and isinstance(node.value, ast.Call | ast.BoolOp | ast.Compare)
                    and "outcome" not in host.text
                    and host.lines(node.lineno, node.lineno).startswith(
                        f"{host.indentation(node)}return"
                    )
                ):
                    yield PlantedEdit(
                        f"{name}: value returned in line {node.lineno} named first",
                        {
                            str(host.path): host.edited(
                                host.swapped(
                                    node,
                                    f"outcome = {host.source(node.value)}\n"
                                    f"{host.indentation(node)}return outcome",
                                )
                            )
                        },
                    )


class FlippedCondition(HarmlessPlanter):
    """
    Turns ``a if c else b`` into ``b if not c else a``.
    """

    @classproperty
    def looks_like(cls) -> str:
        return "rewrites"

    def edits(self, host: HostFile, randomness: random.Random) -> Iterator[PlantedEdit]:
        for name, function in host.functions.items():
            for node in ast.walk(function):
                if isinstance(node, ast.IfExp) and not is_in_format_string(
                    function, node
                ):
                    parts = map(host.source, (node.orelse, node.test, node.body))
                    text = "{} if not ({}) else {}".format(*parts)
                    yield PlantedEdit(
                        f"{name}: conditional value of line {node.lineno} turned round",
                        {str(host.path): host.edited(host.swapped(node, text))},
                    )


PLANTERS: tuple[Planter, ...] = (
    SwappedDefaults(),
    SwappedArguments(),
    SwappedKeywords(),
    TupleByComma(),
    ShiftedStatement(),
    ReorderedStatements(),
    MissedRename(),
    CollidingRename(),
    MissedFunctionRename(),
    ReorderedImports(),
    SideEffectImports(),
    RemovedSideEffectImport(),
    MovedToOtherMeaning(),
    ChangedString(),
    LooserCondition(),
    DroppedFieldAnnotation(),
    SpreadCall(),
    SplitString(),
    CompleteRename(),
    KeywordArgument(),
    SwappedImports(),
    AddedImport(),
    MovedUnchanged(),
    AddedAnnotation(),
    NamedResult(),
    FlippedCondition(),
)
"""
Every kind of edit planted.
"""
