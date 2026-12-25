"""
Follow the repaired lines back past pull requests that only rewrote or moved them.

``python follow.py <clone> <results of read-first> <results>``
"""

from __future__ import annotations

import ast
import json
import keyword
import sys
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import cached_property
from itertools import pairwise
from pathlib import Path

from functions import PythonText
from history import History
from records import Case, PullRequest, RepairedFunction, StoredRecord
from truth import CaseCollection, answers

from basstler.text_file import TextFile

SAME_WORDS = (0.55, 0.8, 0.8, 1.0)
"""
The share of a line's words an earlier passage must hold for the line to be a rewriting
of it, by :meth:`RemovedPassage.distance`.
"""

FEWEST_WORDS = (1, 1, 5, 8)
"""
The words a line needs to be told apart, by the same distance.
"""

CARRIED_SHARE = 0.5
"""
The share of the marked words that must be rewritten for the mistake to be older.
"""

EMPTY_WORDS = frozenset((*map(str.lower, keyword.kwlist), "self", "cls"))
"""
Words that say nothing about where a line comes from.
"""


class Origin(StoredRecord):
    """
    Where the mistake of one case was written.
    """

    case: int
    """
    The number of the case.
    """

    repair: int
    """
    The order of the pull request that repaired it.
    """

    passed: tuple[int, ...]
    """
    The orders of the pull requests that only rewrote or moved it, latest first.
    """

    writer: int | None
    """
    The order of the pull request that wrote it, nothing when it is older than the
    sample.
    """

    position: int | None
    """
    Its place among the writer's ranked functions, if it can be tied to one.
    """

    earlier_lines: tuple[str, ...]
    """
    The oldest lines found that the marked ones rewrite.
    """


class HandReading(StoredRecord):
    """
    What reading a case by hand says about where its mistake was written.
    """

    case: int
    """
    The number of the case.
    """

    drawn: str
    """
    How the case was chosen.
    """

    is_carried: bool | None
    """
    Whether the mistake stood in the code before; nothing when the lines do not tell.
    """


def words_of(text: str) -> frozenset[str]:
    """
    :return: The words of a text in small letters, ``NAME_ONLY`` as two, without what every
        line has and without the names of keyword arguments.
    """
    kept = "".join(it if it.isalnum() or it in "_=" else " " for it in text)
    values = " ".join(it.rpartition("=")[2] for it in kept.split()).replace("_", " ")
    parted = "".join(
        f" {letter}" if letter.isupper() and before.islower() else letter
        for before, letter in pairwise(f" {values}")
    )
    return frozenset(parted.lower().split()) - EMPTY_WORDS


@dataclass(frozen=True, kw_only=True)
class WrittenLine:
    """
    A line with the commit that wrote it.
    """

    commit: str
    """
    The commit.
    """

    path: str
    """
    The file the line had there.
    """

    number: int
    """
    Its number there.
    """

    text: str
    """
    Its text.
    """


@dataclass(frozen=True, kw_only=True)
class RemovedPassage:
    """
    Up to three lines a pull request took away one below the other.
    """

    path: str
    """
    The file before.
    """

    new_path: str
    """
    The file after.
    """

    function_name: str
    """
    The function they stood in, with its classes.
    """

    numbers: tuple[int, ...]
    """
    The numbers of the lines before.
    """

    words: frozenset[str]
    """
    The words in them.
    """

    def distance(self, line: WrittenLine, *, function_name: str) -> int:
        """
        :param function_name: The name of the line's function.
        :return: 0 in the line's function, 1 in one of the same name in another file, 2 in
            another one of the same file, 3 elsewhere.
        """
        is_other_name = (
            self.function_name.split(".")[-1] != function_name.split(".")[-1]
        )
        return 2 * is_other_name + (line.path not in (self.path, self.new_path))


@dataclass(frozen=True)
class FileAtCommit:
    """
    A file as a commit has it.
    """

    history: History
    """
    The history of the commit.
    """

    commit: str
    """
    The commit.
    """

    path: str
    """
    The path of the file.
    """

    @cached_property
    def text(self) -> PythonText:
        """:return: What stands in it."""
        return self.history.file(self.commit, self.path)

    @cached_property
    def lines(self) -> dict[int, WrittenLine]:
        """:return: Its lines by number, each with who wrote it."""
        found: dict[int, WrittenLine] = {}
        about: list[str] = []
        for line in self.history.git(
            *("blame", "-w", "-M", "-C", "--line-porcelain", self.commit),
            *("--", self.path),
        ).split("\n"):
            if not line.startswith("\t"):
                about.append(line)
                continue
            commit, written, number, *_ = about[0].split()
            [path] = [it for it in about if it.startswith("filename ")]
            found[int(number)] = WrittenLine(
                commit=commit,
                path=path.removeprefix("filename "),
                number=int(written),
                text=line[1:],
            )
            about = []
        return found

    @cached_property
    def docstring_lines(self) -> frozenset[int]:
        """:return: The lines in which a text stands as a statement of its own."""
        return frozenset(
            line
            for node in ast.walk(ast.parse(self.text.text))
            if isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
            for line in range(node.lineno, node.end_lineno + 1)
        )


@dataclass(frozen=True, eq=False)
class Following:
    """
    The way back of the lines of a history.
    """

    history: History
    """
    The history.
    """

    pull_requests: list[PullRequest]
    """
    The pull requests of the sample.
    """

    files: dict[tuple[str, str], FileAtCommit] = field(default_factory=dict)
    """
    The files read so far, by commit and path.
    """

    passages: dict[int, list[RemovedPassage]] = field(default_factory=dict)
    """
    What the pull requests looked at so far took away, by their order.
    """

    @cached_property
    def writers(self) -> dict[str, int]:
        """:return: The order of the pull request that brought each commit."""
        return CaseCollection(self.history, self.pull_requests).writers()

    def file(self, commit: str, path: str) -> FileAtCommit:
        """:return: A file of a commit, read once."""
        wanted = FileAtCommit(self.history, commit, path)
        return self.files.setdefault((commit, path), wanted)

    def removed_passages(self, order: int) -> list[RemovedPassage]:
        """:return: What a pull request took away from functions outside tests."""
        if order in self.passages:
            return self.passages[order]
        merge = self.pull_requests[order].merge
        found = self.passages[order] = []
        for file in self.history.changed_files(merge):
            if not (file.is_ranked and file.old_path and file.removed):
                continue
            text = self.file(f"{merge}^1", file.old_path).text
            for start in file.removed:
                if function := text.function_at(start):
                    window = range(start, min(start + 3, function.last_line + 1))
                    numbers = tuple(it for it in window if it in file.removed)
                    passage = RemovedPassage(
                        path=file.old_path,
                        new_path=file.new_path,
                        function_name=function.qualified_name,
                        numbers=numbers,
                        words=words_of(" ".join(file.removed[it] for it in numbers)),
                    )
                    found.append(passage)
        return found

    def function_name(self, line: WrittenLine) -> str:
        """:return: The name of the function a line stands in, with its classes."""
        function = self.file(line.commit, line.path).text.function_at(line.number)
        return function.qualified_name if function else ""

    def rewritten(self, line: WrittenLine) -> list[WrittenLine]:
        """
        :return: The lines the pull request of a line took away and the line rewrites,
            from the nearest function that has any.
        """
        order = self.writers[line.commit]
        words, name = words_of(line.text), self.function_name(line)
        passages = self.removed_passages(order)
        for distance in range(4):
            if len(words) < FEWEST_WORDS[distance]:
                break
            shares = [
                (len(words & it.words) / len(words), it)
                for it in passages
                if it.distance(line, function_name=name) == distance
            ]
            share, passage = max(shares, key=lambda it: it[0], default=(0, None))
            if share >= SAME_WORDS[distance]:
                before = f"{self.pull_requests[order].merge}^1"
                blamed = self.file(before, passage.path).lines
                return [
                    blamed[it]
                    for it in passage.numbers
                    if words & words_of(blamed[it].text)
                ]
        return []

    def step_back(self, lines: list[WrittenLine]) -> list[WrittenLine]:
        """
        :return: The earlier lines that lines rewrite, empty when they are new. Docstrings
            count only where nothing else is given.
        """
        code = [
            it
            for it in lines
            if it.number not in self.file(it.commit, it.path).docstring_lines
        ]
        lines = code or lines
        sizes = [len(words_of(it.text)) for it in lines]
        earlier = [self.rewritten(it) for it in lines]
        carried = sum(size for size, old in zip(sizes, earlier, strict=True) if old)
        if not carried or carried < CARRIED_SHARE * sum(sizes):
            return []
        return list(dict.fromkeys(it for old in earlier for it in old))

    def origin(self, case: Case) -> Origin:
        """:return: Where the mistake of a case was written."""
        before = f"{self.pull_requests[case.repair].merge}^1"
        blamed = self.file(before, case.path).lines
        lines = [blamed[it] for it in case.lines]
        writer: int | None = case.writer
        position: int | None = case.position
        passed: list[int] = []
        while writer is not None and (older := self.step_back(lines)):
            passed.append(writer)
            by_writer = Counter(self.writers.get(it.commit) for it in older)
            writer = by_writer.most_common(1)[0][0]
            lines = [it for it in older if self.writers.get(it.commit) == writer]
            position = None if writer is None else self.position(writer, lines)
        return Origin(
            case=case.number,
            repair=case.repair,
            passed=tuple(passed),
            writer=writer,
            position=position,
            earlier_lines=tuple(it.text for it in lines) if passed else (),
        )

    def position(self, writer: int, lines: list[WrittenLine]) -> int | None:
        """:return: The place of the lines' function among those ranked of their writer."""
        named = Counter((it.path, self.function_name(it)) for it in lines)
        (path, name), _ = named.most_common(1)[0]
        return self.pull_requests[writer].position(path=path, qualified_name=name)


def wrong_cases(folder: Path) -> Iterator[Case]:
    """:return: The cases both readers of the earlier experiment call wrong."""
    verdicts = answers(folder)
    for case in Case.read_all(folder / "cases.jsonl"):
        if set(verdicts[case.number]) == {"wrong"}:
            yield case


def repaired_functions(origins: list[Origin]) -> list[RepairedFunction]:
    """:return: The functions the mistakes were written in, each with its first repair."""
    first: dict[tuple[int, int], int] = {}
    for it in sorted(origins, key=lambda it: it.repair):
        if it.writer is not None and it.position is not None:
            first.setdefault((it.writer, it.position), it.repair)
    return [
        RepairedFunction(writer=writer, position=position, first_repair=repair)
        for (writer, position), repair in sorted(first.items())
    ]


if __name__ == "__main__":
    clone, earlier, folder = map(Path, sys.argv[1:])
    every = PullRequest.read_all(earlier / "pull_requests.jsonl")
    following = Following(History(clone), every)
    origins = [following.origin(it) for it in wrong_cases(earlier)]
    repaired = repaired_functions(origins)
    StoredRecord.write_all(origins, path=folder / "origins.jsonl")
    StoredRecord.write_all(repaired, path=folder / "repaired.jsonl")
    counted = {
        "cases both readers call wrong": len(origins),
        "carried over": sum(bool(it.passed) for it in origins),
        "older than the sample": sum(it.writer is None for it in origins),
        "without a ranked function": sum(
            it.writer is not None and it.position is None for it in origins
        ),
        "repaired functions": len(repaired),
        "pull requests that wrote them": len({it.writer for it in repaired}),
    }
    carried = {it.case: bool(it.passed) for it in origins}
    agreed: defaultdict[str, Counter[bool]] = defaultdict(Counter)
    for reading in HandReading.read_all(folder / "hand_read.jsonl"):
        if reading.is_carried is not None:
            agreed[reading.drawn][reading.is_carried == carried[reading.case]] += 1
    counted["hand-read cases where the rule agrees"] = {
        drawn: f"{it[True]} of {it.total()}" for drawn, it in agreed.items()
    }
    TextFile(path=folder / "truth.json").write(
        text=f"{json.dumps(counted, indent=1)}\n"
    )
