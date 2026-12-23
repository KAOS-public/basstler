"""
Checks a learned rule: on the examples it was learned from, and on what it does to a
whole repository.
"""

from __future__ import annotations

import ast
import difflib
import sys
import tempfile
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from functools import cached_property
from importlib.util import find_spec
from pathlib import Path

import libcst
from pydantic import TypeAdapter

from basstler.code_learning.edits import CodeVersions
from basstler.code_learning.module_names import ImportedName
from basstler.code_learning.rules import LearnedRule, RuleTarget
from basstler.code_learning.shapes import SyntaxShape
from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_rules.fixes import UnfixablePlace
from basstler.json_model import ValidatedJSONModel
from basstler.program_call import ProgramCall
from basstler.text_file import TextFile

# %% on the examples


@dataclass(frozen=True, kw_only=True)
class ComparableModule:
    """
    A module's code, equal to another's where the two do the same and say the same.
    """

    source: str
    """
    The code.
    """

    @cached_property
    def meaning(self) -> tuple[str, tuple[str, ...], tuple[str, ...]]:
        """
        The module's syntax tree without its imports, those imports in no order, and its
        comments.
        """
        tree = ast.parse(self.source)
        imports = sorted(
            f"{ast.dump(alias)} {statement.module} {statement.level}"
            if isinstance(statement, ast.ImportFrom)
            else ast.dump(alias)
            for statement in tree.body
            if isinstance(statement, ast.Import | ast.ImportFrom)
            for alias in statement.names
        )
        tree.body = [
            statement
            for statement in tree.body
            if not isinstance(statement, ast.Import | ast.ImportFrom)
        ]
        module = libcst.parse_module(self.source)
        target = RuleTarget.from_module(module=module, path=Path("module.py"))
        return (
            ast.dump(tree),
            tuple(imports),
            tuple(target.comments_in(node=module)),
        )

    def is_same_as(self, *, other: ComparableModule) -> bool:
        """
        :return: Whether both do and say the same.
        """
        return self.meaning == other.meaning


@dataclass(frozen=True, kw_only=True)
class ExampleOutcome:
    """
    What a rule made of one example.
    """

    name: str
    """
    The example's name.
    """

    difference: str
    """
    How the rule's result differs from the example's file after the correction, as a
    diff; empty where they are the same.
    """

    changed_again: int
    """
    How many places the rule would change in the file after the correction.
    """

    @property
    def is_right(self) -> bool:
        """
        Whether the rule turns before into after and leaves after alone.
        """
        return not self.difference and self.changed_again == 0

    @classmethod
    def from_example(
        cls, *, name: str, rule: LearnedRule, versions: CodeVersions
    ) -> ExampleOutcome:
        """
        :param versions: The example's file before and after the correction.
        :return: What *rule* made of it.
        """
        before, after = (
            libcst.ensure_type(side.shape.node, libcst.Module)
            for side in (versions.before, versions.after)
        )
        path = versions.before.path
        result = rule.applied(
            target=RuleTarget.from_module(module=before, path=path)
        ).module.code
        is_same = ComparableModule(source=result).is_same_as(
            other=ComparableModule(source=after.code)
        )
        findings = rule.findings(target=RuleTarget.from_module(module=after, path=path))
        return cls(
            name=name,
            difference=""
            if is_same
            else "\n".join(
                difflib.unified_diff(
                    after.code.splitlines(),
                    result.splitlines(),
                    "expected",
                    "what the rule gives",
                    lineterm="",
                )
            ),
            changed_again=len(findings.places),
        )


# %% on a repository


class LintFinding(ValidatedJSONModel):
    """
    One thing ruff reports.
    """

    code: str | None
    """
    The rule it breaks, or what stands for a syntax error.
    """

    message: str
    """
    What is wrong.
    """

    filename: str
    """
    The file.
    """


class NameLinter:
    """
    Finds code that does not parse and names nothing defines, with ruff.
    """

    @staticmethod
    def findings(*, sources: Sequence[str]) -> list[Counter[str]]:
        """
        :param sources: The texts of some modules.
        :return: For each of them what is wrong, with how often.
        """
        with tempfile.TemporaryDirectory() as directory:
            for index, source in enumerate(sources):
                TextFile(path=Path(directory) / f"module_{index}.py").write(text=source)
            answer = ProgramCall(
                program=sys.executable,
                arguments=(
                    *("-m", "ruff", "check", "--isolated", "--no-cache"),
                    *("--select", "E9,F821,F811,F401", "--output-format", "json"),
                    Path(directory).as_posix(),
                ),
            ).run()
        found: list[Counter[str]] = [Counter() for _ in sources]
        for finding in TypeAdapter(list[LintFinding]).validate_json(answer.stdout):
            index = int(Path(finding.filename).stem.removeprefix("module_"))
            found[index][f"{finding.code}: {finding.message}"] += 1
        return found


@dataclass(frozen=True, kw_only=True)
class ImportableModules:
    """
    What code of a repository can import: the repository's own files, and what is
    installed.
    """

    paths: tuple[Path, ...]
    """
    The repository's Python files.
    """

    def file_of(self, *, module: str) -> Path | None:
        """
        :param module: A dotted module name.
        :return: The repository's file that holds it, ``None`` where it has none.
        """
        directory = tuple(module.split("."))
        return next(
            (
                path
                for path in self.paths
                if path.with_suffix("").parts[-len(directory) :] == directory
                or path.parts[-len(directory) - 1 :] == (*directory, "__init__.py")
            ),
            None,
        )

    def holds(self, *, imported: ImportedName) -> bool:
        """
        :return: Whether *imported* can be imported, as far as the files tell without
            running any.
        """
        path = self.file_of(module=imported.module)
        if path is not None:
            names = RuleTarget.from_path(path=path).names
            return (
                imported.member is None
                or imported.member in names.assigned
                or imported.member in names.imported
                or self.file_of(module=imported.qualified_name) is not None
            )
        top = imported.module.split(".")[0]
        is_own = any(top in path.parts[:-1] for path in self.paths)
        return not is_own and find_spec(top) is not None


@dataclass(frozen=True, kw_only=True)
class PlaceChange:
    """
    One place a rule changes, as text.
    """

    path: Path
    """
    The file.
    """

    line: int
    """
    The first line of the place.
    """

    before: str
    """
    The code replaced.
    """

    after: str
    """
    The code that takes its place.
    """

    outline: str
    """
    The code replaced with ``_`` for its names and texts, the same for places that look
    alike.
    """

    context: str
    """
    The lines of the file the place is on.
    """


@dataclass(frozen=True, kw_only=True)
class RefusedPlace:
    """
    One place a rule leaves to a person, as text.
    """

    path: Path
    """
    The file.
    """

    line: int
    """
    The first line of the place.
    """

    code: str
    """
    The lines of the file the place is on.
    """

    reason: str
    """
    Why the rule leaves it.
    """


@dataclass(frozen=True, kw_only=True)
class FileChange:
    """
    What a rule does to one file.
    """

    path: Path
    """
    The file.
    """

    before: str
    """
    Its text.
    """

    after: str
    """
    Its text with every place changed.
    """

    is_finished: bool
    """
    Whether the rule found nothing more in :attr:`after`.
    """

    places: tuple[PlaceChange, ...]
    """
    The places changed.
    """

    refused: tuple[RefusedPlace, ...]
    """
    The places left.
    """

    @classmethod
    def from_file(cls, *, rule: LearnedRule, path: Path) -> FileChange | None:
        """
        :return: What *rule* does to the file at *path*, ``None`` where it finds
            nothing in it.
        """
        source_file = EditablePythonSourceFile(path=path)
        source = source_file.read()
        if not rule.may_apply(source=source):
            return None
        target = RuleTarget.from_path(path=path)
        findings = rule.findings(target=target)
        if not findings.places and not findings.undecided:
            return None
        lines = source.splitlines()
        applied = rule.applied(target=target)
        module = target.module.module
        return cls(
            path=path,
            before=source,
            after=applied.module.code,
            is_finished=applied.is_finished,
            places=tuple(
                PlaceChange(
                    path=path,
                    line=place.location.start.line,
                    before=module.code_for_node(place.node),
                    after=module.code_for_node(place.replacement),
                    outline=SyntaxShape.from_node(node=place.node).outline,
                    context="\n".join(
                        lines[place.location.start.line - 1 : place.location.end.line]
                    ),
                )
                for place in findings.places
            ),
            refused=tuple(
                cls.refused_place(path=path, place=place, lines=lines)
                for place in findings.undecided
            ),
        )

    @staticmethod
    def refused_place(
        *, path: Path, place: UnfixablePlace, lines: Sequence[str]
    ) -> RefusedPlace:
        """
        :param lines: The lines of the file.
        :return: *place* as text.
        """
        first, last = place.location.start.line, place.location.end.line
        return RefusedPlace(
            path=path,
            line=first,
            code="\n".join(lines[first - 1 : last]),
            reason=place.reason,
        )


@dataclass(frozen=True, kw_only=True)
class RepositoryRun:
    """
    What a rule does to the files of a repository, none of which is written.
    """

    changes: tuple[FileChange, ...]
    """
    The files the rule found something in.
    """

    searched: tuple[Path, ...]
    """
    Every file it looked in.
    """

    @classmethod
    def from_paths(cls, *, rule: LearnedRule, paths: Sequence[Path]) -> RepositoryRun:
        """
        :param paths: Python files.
        :return: What *rule* does to them.
        """
        found = (FileChange.from_file(rule=rule, path=path) for path in paths)
        return cls(
            changes=tuple(change for change in found if change is not None),
            searched=tuple(paths),
        )

    @property
    def places(self) -> tuple[PlaceChange, ...]:
        """
        Every place changed.
        """
        return tuple(place for change in self.changes for place in change.places)

    @property
    def refused(self) -> tuple[RefusedPlace, ...]:
        """
        Every place left to a person.
        """
        return tuple(place for change in self.changes for place in change.refused)

    def problems(self) -> list[str]:
        """
        :return: What is wrong with the changed files that was not wrong before: code
            that does not parse, a name nothing defines, an import nothing uses any
            more, one of something that is not there, and a file the rule never
            finishes.
        """
        changed = [change for change in self.changes if change.after != change.before]
        found = [
            f"{change.path.as_posix()}: the rule never finds the file finished"
            for change in changed
            if not change.is_finished
        ]
        before, after = (
            NameLinter.findings(sources=sources)
            for sources in (
                [change.before for change in changed],
                [change.after for change in changed],
            )
        )
        for change, old, new in zip(changed, before, after, strict=True):
            found.extend(
                f"{change.path.as_posix()}: {problem}" for problem in (new - old)
            )
            if all(problem.startswith("F") for problem in new):
                found.extend(self.missing_imports(change=change))
        return found

    def missing_imports(self, *, change: FileChange) -> Iterator[str]:
        """
        :param change: A changed file that parses.
        :return: What is wrong with each import it has that it had not before.
        """
        modules = ImportableModules(paths=self.searched)
        before, after = (
            RuleTarget.from_module(
                module=libcst.parse_module(source), path=change.path
            ).names.imported
            for source in (change.before, change.after)
        )
        for name, imported in after.items():
            if (
                name not in before
                and not imported.is_relative
                and not modules.holds(imported=imported)
            ):
                yield (
                    f"{change.path.as_posix()}: nothing provides `{imported.statement}`"
                )
