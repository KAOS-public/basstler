"""
Whole files moved, removed or only laid out again.
"""

from __future__ import annotations

from collections.abc import Iterator
from difflib import SequenceMatcher
from pathlib import PurePosixPath

from basstler.class_property import classproperty

from semantic_diff.action import (
    Action,
    Effect,
    Family,
    Judgement,
    Recognition,
    Transition,
    counted,
    files_text,
    quoted,
)
from semantic_diff.code_base import CodeBase
from semantic_diff.layout import LaidOutLines, Layout, layout_towards
from semantic_diff.source_file import SourceFile


class ReformatStatements(Action):
    """
    Statements written differently with the same code: wrapped, unwrapped, or with other
    quotes or brackets.
    """

    lines: tuple[LaidOutLines, ...]
    """
    The lines written differently.
    """

    @classproperty
    def order(cls) -> int:
        return 0

    @classproperty
    def family(cls) -> Family:
        """
        Code goes elsewhere or is called otherwise.
        """
        return Family.REORGANISING

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        layout = layout_towards(
            recognition.state, recognition.head, frozenset(recognition.state.files)
        )
        if layout.lines:
            yield cls(layout.lines)

    def apply(self, code: CodeBase) -> CodeBase | None:
        return Layout(self.lines).apply(code)

    @property
    def sentence(self) -> str:
        files = files_text(one.file for one in self.lines)
        return (
            f"Lay out {counted(len(self.lines), 'statement')} differently in {files}, "
            "same code"
        )

    def judge(self, transition: Transition) -> Judgement:
        return Judgement(
            Effect.KEEPS, "nothing reads the source text or its line numbers"
        )


class MoveFile(Action):
    """
    A file at another path.
    """

    before: PurePosixPath
    """
    Where it was.
    """

    after: PurePosixPath
    """
    Where it goes.
    """

    @classproperty
    def order(cls) -> int:
        return 10

    @classproperty
    def family(cls) -> Family:
        """
        Code goes elsewhere or is called otherwise.
        """
        return Family.REORGANISING

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        state, head = recognition.state.files, recognition.head.files
        gone = [path for path in sorted(state) if path not in head]
        new = [path for path in sorted(head) if path not in state]
        candidates = sorted(
            (
                (cls.similarity(state[before], head[after]), before, after)
                for before in gone
                for after in new
            ),
            key=lambda candidate: (-candidate[0], candidate[1:]),
        )
        taken: set[PurePosixPath] = set()
        for similarity, before, after in candidates:
            if similarity >= cls.lowest_similarity and not {before, after} & taken:
                taken |= {before, after}
                yield cls(before, after)

    @classproperty
    def lowest_similarity(cls) -> float:
        """
        The share of lines two files must have in common to be one, as git asks for.
        """
        return 0.5

    @staticmethod
    def similarity(before: SourceFile, after: SourceFile) -> float:
        """
        :param before: A file of the state.
        :param after: A file of the head.
        :return: The share of their lines that is in both, in the same order; zero for
            files without a line of code.
        """
        if not before.text.strip() or not after.text.strip():
            return 0.0
        matcher = SequenceMatcher(
            None, before.text.split("\n"), after.text.split("\n"), autojunk=False
        )
        upper = matcher.quick_ratio()
        return matcher.ratio() if upper >= MoveFile.lowest_similarity else upper

    def apply(self, code: CodeBase) -> CodeBase | None:
        if self.before not in code.files or self.after in code.files:
            return None
        moved = SourceFile(self.after, code.files[self.before].text)
        return code.without_file(self.before).with_file(moved)

    @property
    def sentence(self) -> str:
        return f"Move file {self.before} to {self.after}"

    def judge(self, transition: Transition) -> Judgement:
        return Judgement(
            Effect.UNKNOWN,
            "whoever imports or finds the file by its path has to follow",
        )


class RemoveFile(Action):
    """
    A file taken out.
    """

    file: PurePosixPath
    """
    The file.
    """

    @classproperty
    def order(cls) -> int:
        return 89

    @classproperty
    def is_removal(cls) -> bool:
        """
        It only takes something out.
        """
        return True

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        for path in sorted(recognition.state.files):
            if path not in recognition.head.files:
                yield cls(path)

    def apply(self, code: CodeBase) -> CodeBase | None:
        return code.without_file(self.file) if self.file in code.files else None

    @property
    def sentence(self) -> str:
        return f"Remove file {self.file}"

    def judge(self, transition: Transition) -> Judgement:
        if transition.repository.mentions_after(self.file.stem):
            return Judgement(
                Effect.CHANGES, f"{quoted(self.file.stem)} is still mentioned elsewhere"
            )
        return Judgement(Effect.UNKNOWN, "nothing left mentions it by name")
