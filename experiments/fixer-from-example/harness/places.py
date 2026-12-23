"""
Every place some rules change in a tree of files, each applied alone, in a form that two
rules can be compared by.

``python places.py <tree name> <tree> <output directory> <learned rules> <rule>...``, a
rule being ``hand/<checker name>`` or a directory such as ``A/FileUriChecker/3-examples``.
"""

from __future__ import annotations

import ast
import hashlib
import json
import sys
from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import asdict, dataclass, field
from pathlib import Path
from types import ModuleType, TracebackType

import libcst

from basstler.code_learning.module_names import ImportedName
from basstler.code_learning.rule_file import RuleFile
from basstler.code_learning.rules import (
    LearnedRule,
    PlaceRewriter,
    RulePlace,
    RuleTarget,
)
from basstler.code_modification.actions import ImportInsertion
from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_modification.subclass_names import SubclassNameFinder
from basstler.code_rules import rules
from basstler.code_rules.fixes import FixableChecker, UnfixablePlace
from basstler.code_rules.posix_path_text import PosixPathTextChecker
from basstler.code_rules.rule_module import RuleModule
from basstler.locations import PathEnumeration
from basstler.text_file import TextFile

SKIPPED_PARTS = frozenset({"rule-fixes", "code-learning", "experiments", ".venv"})
"""
The directories whose files are not part of the repository's code: the examples
themselves, and the experiments.
"""

UNPARSABLE = "does not parse: "
"""
What the hash of a changed statement that is no longer Python starts with.
"""


@dataclass(frozen=True, kw_only=True)
class ComparablePlace:
    """
    One place changed alone; two rules agree on it when the five fields of
    :attr:`key` are the same.
    """

    path: str
    """
    The file, relative to the tree.
    """

    line: int
    """
    The first line of the code changed.
    """

    before: str
    """
    The code replaced.
    """

    after: str
    """
    The code that takes its place.
    """

    key: tuple[str, str, str, str, int]
    """
    The file's name, the statement before and after by their syntax trees, the imports the
    file lacks, and which of the equal statements of the file it is.
    """


@dataclass(kw_only=True)
class TreeFiles:
    """
    The Python files of one tree.
    """

    root: Path
    """
    The directory of the tree.
    """

    @property
    def paths(self) -> list[Path]:
        """
        The files, in order.
        """
        return sorted(
            path
            for path in self.root.rglob("*.py")
            if not SKIPPED_PARTS.intersection(path.relative_to(self.root).parts)
        )


# %% the two kinds of fixer


class PlaceSource(ABC):
    """
    What finds the places of a module.
    """

    @abstractmethod
    def places(self, *, target: RuleTarget) -> Iterator[RulePlace | UnfixablePlace]:
        """
        :return: Each place it changes in *target*, and each it leaves to a person.
        """

    def may_apply(self, *, source: str) -> bool:
        """
        :return: Whether a file with this text can hold a place.
        """
        return True


@dataclass(kw_only=True)
class LearnedPlaces(PlaceSource):
    """
    The places of a learned rule.
    """

    rule: LearnedRule
    """
    The rule.
    """

    def places(self, *, target: RuleTarget) -> Iterator[RulePlace | UnfixablePlace]:
        findings = self.rule.findings(target=target)
        yield from findings.places
        yield from findings.undecided

    def may_apply(self, *, source: str) -> bool:
        return self.rule.may_apply(source=source)


@dataclass(kw_only=True)
class TreeSubclassNameFinder(SubclassNameFinder):
    """
    Reads the modules imported from in the tree itself, not in the installed package.
    """

    files: list[Path]
    """
    The files of the tree.
    """

    def names_in_module(self, *, dotted_name: str) -> frozenset[str]:
        if dotted_name in self.names_by_module:
            return self.names_by_module[dotted_name]
        self.names_by_module[dotted_name] = frozenset()
        ending = tuple(Path(*dotted_name.split(".")).with_suffix(".py").parts)
        for path in self.files:
            if path.parts[-len(ending) :] == ending:
                self.names_by_module[dotted_name] = self.names_in(
                    module=EditablePythonSourceFile(path=path).parse()
                )
                break
        return self.names_by_module[dotted_name]


@dataclass(kw_only=True)
class HandWrittenPlaces(PlaceSource):
    """
    The places of a checker with a hand-written fixer.
    """

    checker: FixableChecker
    """
    The checker.
    """

    @classmethod
    def from_name(cls, *, name: str, files: list[Path]) -> HandWrittenPlaces:
        """
        :param name: The class name of a checker.
        :param files: The files of the tree it is run on.
        :return: Its places.
        """
        checker = next(
            checker
            for checker in RuleModule(module=rules).fixable_checkers
            if type(checker).__name__ == name
        )
        if isinstance(checker, PosixPathTextChecker):
            checker = PosixPathTextChecker(
                enumerations=TreeSubclassNameFinder(
                    base_class=PathEnumeration, files=files
                )
            )
        return cls(checker=checker)

    def places(self, *, target: RuleTarget) -> Iterator[RulePlace | UnfixablePlace]:
        if target.path.name == "directory_tree.py":
            return
        for specification in self.checker.specifications_of_module(
            module=target.module
        ):
            yield RulePlace(
                location=specification.location,
                node=specification.node,
                replacement=self.checker.fix.replacement(specification=specification),
                imports=tuple(
                    ImportedName(module=imported.__name__)
                    if isinstance(imported, ModuleType)
                    else ImportedName(
                        module=ImportInsertion.exporting_module(imported=imported),
                        member=imported.__name__,
                    )
                    for imported in self.checker.fix.required_imports(
                        specification=specification
                    )
                ),
            )
        yield from self.checker.unfixable_places(module=target.module)


# %% comparable places


@dataclass(kw_only=True)
class StatementFinder(libcst.CSTVisitor):
    """
    Finds the innermost statement around each of some nodes.
    """

    wanted: set[int]
    """
    The identities of the nodes.
    """

    found: dict[int, libcst.CSTNode] = field(default_factory=dict)
    """
    The statement around each, by the node's identity.
    """

    order: list[libcst.CSTNode] = field(default_factory=list)
    """
    Every statement met, in order.
    """

    open_statements: list[libcst.CSTNode] = field(default_factory=list)
    """
    The statements around the node being visited, the innermost last.
    """

    def __post_init__(self) -> None:
        super().__init__()

    def on_visit(self, node: libcst.CSTNode) -> bool:
        if isinstance(node, libcst.BaseStatement):
            self.open_statements.append(node)
            self.order.append(node)
        if id(node) in self.wanted:
            self.found[id(node)] = self.open_statements[-1]
        return True

    def on_leave(self, original_node: libcst.CSTNode) -> None:
        if isinstance(original_node, libcst.BaseStatement):
            self.open_statements.pop()


def tree_hash(node: libcst.CSTNode) -> str:
    """
    :return: A short text that is the same for statements with the same syntax tree;
        code that does not parse says so in it.
    """
    source = libcst.Module([]).code_for_node(node)
    meaning = f"{UNPARSABLE}{source}"
    with suppress(SyntaxError):
        meaning = ast.dump(ast.parse(source))
    digest = hashlib.sha256(meaning.encode()).hexdigest()[:16]
    return f"{UNPARSABLE}{digest}" if meaning.startswith(UNPARSABLE) else digest


def file_places(
    *, places: PlaceSource, target: RuleTarget, relative: str
) -> list[ComparablePlace | dict[str, object]]:
    """
    :param target: A file.
    :param relative: Its path in the tree.
    :return: Every place changed in it, comparable, and every place left, as a record.
    """
    found = list(places.places(target=target))
    changed = [place for place in found if isinstance(place, RulePlace)]
    results: list[ComparablePlace | dict[str, object]] = [
        {"path": relative, "line": place.location.start.line, "reason": place.reason}
        for place in found
        if isinstance(place, UnfixablePlace)
    ]
    if not changed:
        return results
    finder = StatementFinder(wanted={id(place.node) for place in changed})
    target.module.module.visit(finder)
    hashes: dict[int, str] = {}
    seen: Counter[str] = Counter()
    ordinals: dict[int, int] = {}
    for statement in finder.order:
        hashes[id(statement)] = tree_hash(statement)
        ordinals[id(statement)] = seen[hashes[id(statement)]]
        seen[hashes[id(statement)]] += 1
    for place in changed:
        statement = finder.found[id(place.node)]
        rewritten = statement.visit(PlaceRewriter(places=(place,)))
        results.append(
            ComparablePlace(
                path=relative,
                line=place.location.start.line,
                before=target.module.module.code_for_node(place.node),
                after=target.module.module.code_for_node(place.replacement),
                key=(
                    target.path.name,
                    hashes[id(statement)],
                    tree_hash(rewritten),
                    "; ".join(
                        sorted(
                            imported.statement
                            for imported in place.missing_imports(names=target.names)
                        )
                    ),
                    ordinals[id(statement)],
                ),
            )
        )
    return results


@dataclass(kw_only=True)
class Crashes:
    """
    Notes the errors a rule raises instead of ending the run.
    """

    noted: list[str] = field(default_factory=list)
    """
    What was raised, one line each.
    """

    def __enter__(self) -> None:
        """
        Nothing to do before.
        """

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> bool:
        """
        :return: Whether the error is noted and the run goes on.
        """
        if not isinstance(error, Exception):
            return False
        self.noted.append(repr(error)[:300])
        return True


@dataclass(kw_only=True)
class SourceRun:
    """
    One rule being run on a tree.
    """

    source: PlaceSource
    """
    The rule.
    """

    output: Path
    """
    The file its places are written to.
    """

    results: list[ComparablePlace | dict[str, object]] = field(default_factory=list)
    """
    The places so far.
    """

    crashes: Crashes = field(default_factory=Crashes)
    """
    The files it raised an error in.
    """

    def write(self, *, tree_name: str) -> None:
        """
        Write the places as JSON.
        """
        self.output.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=self.output).write(
            text=json.dumps(
                {
                    "tree": tree_name,
                    "changed": [
                        asdict(place)
                        for place in self.results
                        if isinstance(place, ComparablePlace)
                    ],
                    "left": [
                        place for place in self.results if isinstance(place, dict)
                    ],
                    "crashes": self.crashes.noted,
                },
                indent=0,
            )
        )


if __name__ == "__main__":
    tree_name, root, output, learned, *names = sys.argv[1:]
    tree_files = TreeFiles(root=Path(root).resolve())
    paths = tree_files.paths
    runs = [
        SourceRun(
            source=HandWrittenPlaces.from_name(
                name=name.removeprefix("hand/"), files=paths
            )
            if name.startswith("hand/")
            else LearnedPlaces(
                rule=RuleFile(path=Path(learned) / name / "rule.py").load()
            ),
            output=Path(output) / name / f"{tree_name}.json",
        )
        for name in names
    ]
    for path in paths:
        text = EditablePythonSourceFile(path=path).read()
        wanted = [run for run in runs if run.source.may_apply(source=text)]
        if not wanted:
            continue
        file_target = RuleTarget.from_path(path=path)
        for run in wanted:
            with run.crashes:
                run.results.extend(
                    file_places(
                        places=run.source,
                        target=file_target,
                        relative=path.relative_to(tree_files.root).as_posix(),
                    )
                )
    for run in runs:
        run.write(tree_name=tree_name)
