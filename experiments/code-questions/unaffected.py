"""
Measures how often static facts prove that a test never runs a function, and how often
such a proof is false, against what the recorded tests ran.
"""

from __future__ import annotations

import argparse
import ast
import json
import random
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from functools import cached_property
from pathlib import Path, PurePosixPath
from typing import Any

from copies import basstler_copy, krrood_copy
from pilot import SEED, Pilot, PilotFolder
from questions import QuestionDraw

DefinitionNode = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
"""
The syntax tree of a function or class.
"""


@dataclass(frozen=True)
class ProofCounts:
    """
    What one kind of fact proves about pairs of a function and a test.
    """

    facts: str
    """
    The facts the proofs rest on.
    """

    pairs_never_run: int
    """
    The pairs whose test did not run the function.
    """

    proven: int
    """
    Those the facts prove.
    """

    pairs_run: int
    """
    The pairs whose test ran the function.
    """

    falsely_proven: int
    """
    Those the facts call impossible all the same.
    """


@dataclass
class ImportReach:
    """
    The files a file loads, directly or through others, as the catalogue lists them.
    """

    definitions: Sequence[Mapping[str, Any]]
    """
    The definitions the catalogue lists.
    """

    type_only_names: Mapping[str, frozenset[str]] = field(default_factory=dict)
    """
    The names each file imports for type checkers alone, which the catalogue does not
    tell apart; none left out by default.
    """

    @cached_property
    def files_by_module(self) -> Mapping[str, str]:
        """
        The file of each module.
        """
        return {
            definition["qualified_name"]: definition["file"]
            for definition in self.definitions
            if definition["kind"] == "module"
        }

    def enclosing_files(self, dotted_path: str) -> Iterator[str]:
        """
        The files of a dotted path's module and of the packages around it.
        """
        while dotted_path:
            if dotted_path in self.files_by_module:
                yield self.files_by_module[dotted_path]
            dotted_path = dotted_path.rpartition(".")[0]

    @cached_property
    def imported_files(self) -> Mapping[str, frozenset[str]]:
        """
        The files each file loads itself.
        """
        return {
            definition["file"]: frozenset(
                file
                for path in (
                    definition["qualified_name"],
                    *(
                        imported["reference"].get(
                            "qualified_name", imported["reference"]["text"]
                        )
                        for imported in definition["imports"]
                        if imported["bound_name"]
                        not in self.type_only_names.get(definition["file"], ())
                    ),
                )
                for file in self.enclosing_files(path)
            )
            for definition in self.definitions
            if definition["kind"] == "module"
        }

    def reached(self, files: Iterable[str]) -> frozenset[str]:
        """
        Every file loaded once these are.
        """
        found = set(files)
        waiting = list(found)
        while waiting:
            new = self.imported_files.get(waiting.pop(), frozenset()) - found
            found |= new
            waiting.extend(new)
        return frozenset(found)


def type_only_names(source: str) -> frozenset[str]:
    """
    The names a file imports only where ``TYPE_CHECKING`` holds, so never while running.
    """
    return frozenset(
        alias.asname or alias.name
        for block in ast.walk(ast.parse(source))
        if isinstance(block, ast.If) and "TYPE_CHECKING" in ast.unparse(block.test)
        for statement in block.body
        for node in ast.walk(statement)
        if isinstance(node, ast.Import | ast.ImportFrom)
        for alias in node.names
    )


@dataclass
class NameReach:
    """
    The definitions a definition can lead to when every identifier in its text, strings
    included, may stand for every definition of that name.
    """

    root: Path
    """
    The repository's root directory.
    """

    files: Sequence[str]
    """
    The files whose definitions are followed.
    """

    names_by_definition: dict[tuple[str, str], frozenset[str]] = field(
        default_factory=dict
    )
    """
    The identifiers in each definition's text, by its file and qualified name.
    """

    definitions_by_name: dict[str, set[tuple[str, str]]] = field(
        default_factory=lambda: defaultdict(set)
    )
    """
    The definitions of each name; a class stands for what Python calls on it by itself.
    """

    def __post_init__(self) -> None:
        """
        Read every definition of the files.
        """
        for file in self.files:
            source = (self.root / file).read_text(encoding="utf-8")
            tree = ast.parse(source)
            self.add(file, "", tree)

    def add(self, file: str, prefix: str, node: ast.AST) -> None:
        """
        Add a definition and those it holds, each with the names of its own text.
        """
        held = [
            inner
            for inner in ast.walk(node)
            if inner is not node and self.holds(node, inner)
        ]
        own = self.identifiers(node, frozenset(map(id, held)))
        key = (file, prefix)
        implicit = {
            inner.name
            for inner in held
            if isinstance(node, ast.ClassDef) and inner.name.startswith("__")
        }
        self.names_by_definition[key] = frozenset(own | implicit)
        for inner in held:
            name = f"{prefix}.{inner.name}".lstrip(".")
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                name = f"{prefix}.<locals>.{inner.name}"
                self.names_by_definition[key] |= {inner.name}
            self.definitions_by_name[inner.name].add((file, name))
            self.add(file, name, inner)

    def holds(self, node: ast.AST, inner: ast.AST) -> bool:
        """
        Whether a definition is held directly by another, with no definition between.
        """
        return isinstance(inner, DefinitionNode) and id(inner) in self.direct(node)

    def direct(self, node: ast.AST) -> frozenset[int]:
        """
        The identities of the definitions a node holds directly.
        """
        found: set[int] = set()
        waiting = list(ast.iter_child_nodes(node))
        while waiting:
            inner = waiting.pop()
            if isinstance(inner, DefinitionNode):
                found.add(id(inner))
                continue
            waiting.extend(ast.iter_child_nodes(inner))
        return frozenset(found)

    def identifiers(self, node: ast.AST, held: frozenset[int]) -> set[str]:
        """
        The identifiers in a definition's own text, the definitions it holds left out but
        for their decorators.
        """
        found: set[str] = set()
        waiting = list(ast.iter_child_nodes(node))
        while waiting:
            inner = waiting.pop()
            if id(inner) in held and isinstance(inner, DefinitionNode):
                waiting.extend(inner.decorator_list)
                continue
            match inner:
                case ast.Name():
                    found.add(inner.id)
                case ast.Attribute():
                    found.add(inner.attr)
                case ast.arg():
                    found.add(inner.arg)
                case ast.keyword(arg=str() as name):
                    found.add(name)
                case ast.alias():
                    found.add(inner.name.rpartition(".")[2])
                case ast.Constant(value=str() as text):
                    found.update(words(text))
            waiting.extend(ast.iter_child_nodes(inner))
        return found

    def reached(self, starts: Iterable[tuple[str, str]]) -> frozenset[tuple[str, str]]:
        """
        Every definition some start can lead to.
        """
        found = set(starts)
        waiting = list(found)
        while waiting:
            for name in self.names_by_definition.get(waiting.pop(), frozenset()):
                new = self.definitions_by_name.get(name, set()) - found
                found |= new
                waiting.extend(new)
        return frozenset(found)


FACTS = ("imports", "imports that run", "names in the text")
"""
The kinds of static fact compared: every import the catalogue lists, those not meant for
type checkers alone, and the identifiers in each definition's text.
"""


def measure(draw: QuestionDraw, sample_size: int) -> Iterator[ProofCounts]:
    """
    Count the proofs of each kind of fact over a sample of tests and every function.
    """
    imports = ImportReach(draw.definitions)
    every_file = sorted(imports.files_by_module.values())
    readable = [
        file
        for file in every_file
        if "/dataset/" not in file and not file.startswith("experiments/")
    ]
    in_scope = (
        tuple(str(root.relative_to(draw.copy.root)) for root in draw.copy.source_roots)
        + tuple(str(group.folder) for group in draw.copy.groups)
        + ("test_support/",)
    )
    running_imports = ImportReach(
        draw.definitions,
        {
            file: type_only_names((draw.copy.root / file).read_text(encoding="utf-8"))
            for file in readable
        },
    )
    names = NameReach(
        draw.copy.root,
        [
            file
            for file in readable
            if file.startswith(in_scope) or file.endswith("conftest.py")
        ],
    )
    passing = sorted(frozenset().union(*draw.passing.values()))
    tests = random.Random(f"{SEED}/unaffected").sample(passing, sample_size)
    functions = {
        name: (
            definition["file"],
            name.removeprefix(definition["module"] + "."),
        )
        for name, definition in draw.functions.items()
    }
    counts = {kind: [0, 0, 0, 0] for kind in FACTS}
    for test in tests:
        file, _, name = test.partition("::")
        name = name.partition("[")[0].replace("::", ".")
        folder = draw.group_of(test).folder
        loaded = [file, *conftests(file, folder, every_file)]
        by_import = imports.reached(loaded)
        by_running_import = running_imports.reached(loaded)
        by_name = names.reached(
            [(file, name), (file, name.rpartition(".")[0])]
            + [
                key
                for key in names.names_by_definition
                if key[0] in loaded[1:] or key == (file, "")
            ]
        )
        ran = draw.record.functions_by_test.get(test, frozenset())
        for function, key in functions.items():
            unreachable = {
                "imports": key[0] not in by_import,
                "imports that run": key[0] not in by_running_import,
                "names in the text": key not in by_name,
            }
            for kind, is_proven in unreachable.items():
                start = 2 if function in ran else 0
                counts[kind][start] += 1
                counts[kind][start + 1] += is_proven
    for kind, values in counts.items():
        yield ProofCounts(kind, *values)


def words(text: str) -> list[str]:
    """
    The words of a text that could name something in the code.
    """
    return "".join(
        character if character.isalnum() or character == "_" else " "
        for character in text
    ).split()


def conftests(file: str, folder: PurePosixPath, files: Iterable[str]) -> list[str]:
    """
    The ``conftest.py`` files pytest loads for a test file, those of its group alone.
    """
    return [
        other
        for other in files
        if other.endswith("conftest.py")
        and Path(file).is_relative_to(Path(other).parent)
        and Path(other).is_relative_to(folder)
    ]


def main() -> None:
    """
    Print the counts of one repository as JSON.
    """
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("repository", choices=("basstler", "krrood"))
    parser.add_argument("copy", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--sample", type=int, default=200)
    options = parser.parse_args()
    copy = (
        basstler_copy(options.copy)
        if options.repository == "basstler"
        else krrood_copy(options.copy, options.copy)
    )
    draw = Pilot(copy=copy, folder=PilotFolder(options.folder)).draw()
    print(json.dumps([asdict(counts) for counts in measure(draw, options.sample)]))


if __name__ == "__main__":
    main()
