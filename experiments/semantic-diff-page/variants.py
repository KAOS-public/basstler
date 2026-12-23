"""
The two other ways of deciding what is the same, for comparison with the page's own.
"""

from __future__ import annotations

import ast
import tempfile
import types
from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Hashable, Iterator
from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import Path, PurePosixPath

from basstler.code_catalogue.python_source import LineSpan
from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange, FileVersions
from basstler.github.pull_request_changes import (
    PullRequestChanges,
    RestPullRequest,
    StartCommit,
    StartReason,
)
from basstler.locations import FileSuffix
from basstler.review_triage.comparison import MechanicalFile
from basstler.review_triage.mechanical_split import MechanicalTree
from basstler.review_triage.triage import PullRequestTriager
from basstler.semantic_diff.code_part import CodePart
from basstler.semantic_diff.git_baseline import DiffMark
from basstler.text_file import TextFile

# %% the lines of one file


@dataclass(frozen=True)
class LeftInFile:
    """
    The lines of one file left to read.
    """

    path: PurePosixPath
    """
    The file.
    """

    base: dict[int, str] = field(default_factory=dict)
    """
    The base's lines that are not blank, by number.
    """

    head: dict[int, str] = field(default_factory=dict)
    """
    The head's lines that are not blank, by number.
    """

    @classmethod
    def between(cls, path: PurePosixPath, base: str, head: str) -> LeftInFile:
        """
        :param path: The file.
        :param base: Its text before.
        :param head: Its text after.
        :return: The lines git shows as changed, whitespace aside.
        """
        with tempfile.TemporaryDirectory() as directory:
            before, after = Path(directory) / "base.py", Path(directory) / "head.py"
            TextFile(before).write(base)
            TextFile(after).write(head)
            output = (
                GitCommandRunner(Path(directory))
                .attempt(
                    *("diff", "--no-index", "--ignore-all-space", "--unified=0"),
                    *("--no-color", before.name, after.name),
                )
                .output
            )
        found = cls(path)
        sides = {DiffMark.REMOVED: found.base, DiffMark.ADDED: found.head}
        numbers = {DiffMark.REMOVED: 0, DiffMark.ADDED: 0}
        in_header = True
        for line in output.split("\n"):
            if line.startswith(DiffMark.HUNK):
                in_header = False
                for place in line.split(" ")[1:3]:
                    first = place[1:].partition(",")[0]
                    numbers[DiffMark(place[0])] = int(first)
                continue
            if in_header or not line.startswith((DiffMark.REMOVED, DiffMark.ADDED)):
                continue
            mark = DiffMark(line[0])
            if line[1:].strip():
                sides[mark][numbers[mark]] = line[1:]
            numbers[mark] += 1
        return found

    @property
    def count(self) -> int:
        """
        How many lines are left.
        """
        return len(self.base) + len(self.head)


# %% a way of deciding


@dataclass(frozen=True)
class Variant(ABC):
    """
    Decides which changed lines of a commit range are left to read.
    """

    changes: CommitRange
    """
    The commits.
    """

    @abstractmethod
    def files_left(self) -> Iterator[LeftInFile]:
        """
        :return: The lines left of each changed Python file.
        """

    @cached_property
    def python_files(self) -> tuple[FileVersions, ...]:
        """
        The changed Python files.
        """
        return tuple(
            change
            for change in self.changes.file_versions()
            if change.path.suffix == FileSuffix.PYTHON
        )

    def lines_left(self) -> dict[CodePart, int]:
        """
        :return: How many lines are left of each part.
        """
        counts: Counter[CodePart] = Counter()
        for left in self.files_left():
            counts[CodePart.of_file(left.path)] += left.count
        return {part: counts[part] for part in CodePart}


# %% git's own diff


@dataclass(frozen=True)
class GitDiffVariant(Variant):
    """
    Proves nothing: what git shows, whitespace aside, is left.
    """

    def files_left(self) -> Iterator[LeftInFile]:
        for change in self.python_files:
            yield LeftInFile.between(
                change.path, change.base_text or "", change.head_text or ""
            )


# %% A: what the review triage proves


@dataclass(frozen=True)
class ReviewTriageVariant(Variant):
    """
    The review triage's provers, on whole files and then on single statements; what git
    shows between the file with every proven change made and the head is left.
    """

    def files_left(self) -> Iterator[LeftInFile]:
        files = self.changes.file_versions()
        nobody = {"repo": None, "ref": "branch"}
        changes = PullRequestChanges(
            RestPullRequest.from_json(
                {
                    "number": 1,
                    "node_id": "",
                    "body": "",
                    "base": {**nobody, "sha": self.changes.base_commit},
                    "head": {**nobody, "sha": self.changes.head_commit},
                }
            ),
            self.changes,
            files,
            StartCommit(self.changes.base_commit, StartReason.GIVEN_COMMIT),
        )
        triager = replace(PullRequestTriager(), rules=frozenset()).file_triager(changes)
        tree = MechanicalTree(changes, triager)
        for change in self.python_files:
            if isinstance(triager.triage(change), MechanicalFile):
                yield LeftInFile(change.path)
                continue
            yield LeftInFile.between(
                change.path, tree.mechanical_text(change) or "", change.head_text or ""
            )


# %% C: what the compiler turns into the same code


@dataclass(frozen=True)
class CompiledDefinitions:
    """
    The functions of one file as the compiler turns them into code, which runs none.
    """

    text: str
    """
    The file.
    """

    @cached_property
    def codes(self) -> dict[str, list[Hashable]]:
        """
        What each function compiles to, by its path, with what is defined in it.
        """
        found: dict[str, list[Hashable]] = {}
        pending = [compile(self.text, "file.py", "exec", dont_inherit=True)]
        while pending:
            code = pending.pop()
            inner = [
                part for part in code.co_consts if isinstance(part, types.CodeType)
            ]
            pending += inner
            found.setdefault(code.co_qualname, []).append(self.meaning(code))
        return found

    @classmethod
    def meaning(cls, code: types.CodeType) -> Hashable:
        """
        :param code: A compiled function.
        :return: What it does, without the lines it is on.
        """
        return (
            code.co_name,
            code.co_code,
            code.co_exceptiontable,
            code.co_flags,
            code.co_argcount,
            code.co_posonlyargcount,
            code.co_kwonlyargcount,
            code.co_names,
            code.co_varnames,
            code.co_freevars,
            code.co_cellvars,
            tuple(
                cls.meaning(part)
                if isinstance(part, types.CodeType)
                else (type(part).__name__, repr(part))
                for part in code.co_consts
            ),
        )

    @cached_property
    def spans(self) -> dict[str, list[LineSpan]]:
        """
        The lines of the body of each function, by its path.
        """
        found: dict[str, list[LineSpan]] = {}
        pending = [("", node) for node in ast.parse(self.text).body]
        while pending:
            prefix, node = pending.pop()
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                span = LineSpan(node.body[0].lineno, node.end_lineno)
                found.setdefault(f"{prefix}{node.name}", []).append(span)
            elif isinstance(node, ast.ClassDef):
                pending += [(f"{prefix}{node.name}.", inner) for inner in node.body]
        return found


@dataclass(frozen=True)
class CompiledCodeVariant(GitDiffVariant):
    """
    Takes out of git's diff every line in the body of a function that compiles to the
    same code at the same place, its comments aside.
    """

    def files_left(self) -> Iterator[LeftInFile]:
        for change, left in zip(self.python_files, super().files_left(), strict=True):
            if change.base_text is None or change.head_text is None:
                yield left
                continue
            base = CompiledDefinitions(change.base_text)
            head = CompiledDefinitions(change.head_text)
            same = [
                name
                for name in base.spans
                if len(base.codes.get(name, ())) == 1
                and base.codes[name] == head.codes.get(name)
            ]
            yield LeftInFile(
                change.path,
                self.outside(left.base, [base.spans[name][0] for name in same]),
                self.outside(left.head, [head.spans[name][0] for name in same]),
            )

    @staticmethod
    def outside(lines: dict[int, str], spans: list[LineSpan]) -> dict[int, str]:
        """
        :param lines: Lines, by number.
        :param spans: The bodies proven the same.
        :return: The lines in none of them, and those that are comments.
        """
        return {
            number: text
            for number, text in lines.items()
            if "#" in text
            or not any(span.first <= number <= span.last for span in spans)
        }
