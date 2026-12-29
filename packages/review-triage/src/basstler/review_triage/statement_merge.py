"""
A version of a Python file between two others: the later version's text of every
statement whose change the triage proves mechanical, the earlier version's elsewhere.
"""

from __future__ import annotations

import ast
import copy
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from enum import StrEnum
from functools import cached_property

from basstler.git.commit_range import FileVersions
from basstler.review_triage.comparison import MechanicalFile
from basstler.review_triage.python_source import PythonSource
from basstler.review_triage.source_positions import SourcePositions, TextEdit
from basstler.review_triage.triage import FileTriager

# %% the lines statements occupy


@dataclass(frozen=True, kw_only=True)
class StatementLines:
    """
    A statement of a block, with the blank lines and comments between it and the
    statement before it.
    """

    statement: ast.stmt
    """
    The statement.
    """

    first: int
    """
    The first of its lines, counted from one.
    """

    end: int
    """
    The line after its last.
    """

    @property
    def is_definition(self) -> bool:
        """
        Whether it holds a block of statements of its own that is merged statement by
        statement.
        """
        return isinstance(
            self.statement, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
        )

    @property
    def is_import(self) -> bool:
        """
        Whether it is an import, which a module may gain or lose and still change
        mechanically.
        """
        return isinstance(self.statement, ast.Import | ast.ImportFrom)

    @property
    def code(self) -> str:
        """
        Its code as the triage compares it, an import as it is written.
        """
        if self.is_import:
            return ast.dump(self.statement)
        module = ast.Module([copy.deepcopy(self.statement)], [])
        PythonSource.strip_to_code(tree=module)
        return ast.dump(module)


@dataclass(frozen=True, kw_only=True)
class StatementBlock:
    """
    The statements of a module, or of the body of a function or class.
    """

    statements: tuple[StatementLines, ...]
    """
    The statements, in their order.
    """

    is_module: bool = False
    """
    Whether they are a module's own, which may gain and lose imports.
    """

    @classmethod
    def from_module(cls, *, source: PythonSource) -> StatementBlock:
        """
        :param source: A Python file.
        :return: The module's own statements.
        """
        return cls(
            statements=cls.lines_of(statements=source.tree.body, first=1),
            is_module=True,
        )

    @classmethod
    def from_definition(
        cls, *, definition: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
    ) -> StatementBlock:
        """
        :param definition: A function or class.
        :return: The statements of its body.
        """
        return cls(
            statements=cls.lines_of(
                statements=definition.body,
                first=PythonSource.first_line_of(statement=definition.body[0]),
            )
        )

    @staticmethod
    def lines_of(
        *, statements: list[ast.stmt], first: int
    ) -> tuple[StatementLines, ...]:
        """
        :param statements: The statements of a block.
        :param first: The line the first of them starts at, with what stands above it.
        :return: Each statement's lines; none at all when two of them share a line, as
            neither can then be replaced alone.
        """
        lines: list[StatementLines] = []
        start = first
        for statement in statements:
            if PythonSource.first_line_of(statement=statement) < start:
                return ()
            end = (statement.end_lineno or statement.lineno) + 1
            lines.append(StatementLines(statement=statement, first=start, end=end))
            start = end
        return tuple(lines)


# %% pairing the two versions' statements


class MatchedRun(StrEnum):
    """
    The tag :class:`difflib.SequenceMatcher` gives a run of items the two sequences
    share.
    """

    SHARED = "equal"
    """
    The run is the same in both sequences.
    """


@dataclass(frozen=True, kw_only=True)
class MergeCandidate:
    """
    An edit worth trying, and the finer ones to try when it is not mechanical.
    """

    edit: TextEdit | None
    """
    The edit, ``None`` when only the finer ones can be tried.
    """

    finer: tuple[MergeCandidate, ...] = ()
    """
    Edits of parts of the same lines.
    """


@dataclass(frozen=True, kw_only=True)
class StatementAlignment:
    """
    Pairs the statements of two versions of a Python file by their code, and lists the
    edits of the earlier version's statements worth trying.
    """

    earlier: PythonSource
    """
    The earlier version, ending in a newline.
    """

    later: PythonSource
    """
    The later version, ending in a newline.
    """

    @cached_property
    def earlier_positions(self) -> SourcePositions:
        """
        The positions in the earlier version's text.
        """
        return SourcePositions(text=self.earlier.text)

    @cached_property
    def later_positions(self) -> SourcePositions:
        """
        The positions in the later version's text.
        """
        return SourcePositions(text=self.later.text)

    def candidates(self) -> tuple[MergeCandidate, ...]:
        """
        :return: The edits to try, in the order of the file.
        """
        return self.block_candidates(
            earlier=StatementBlock.from_module(source=self.earlier),
            later=StatementBlock.from_module(source=self.later),
        )

    def block_candidates(
        self, *, earlier: StatementBlock, later: StatementBlock
    ) -> tuple[MergeCandidate, ...]:
        """
        :param earlier: A block of the earlier version.
        :param later: The block in the same place in the later version.
        :return: The edits of the earlier block's statements to try.
        """
        if not earlier.statements or not later.statements:
            return ()
        matcher = SequenceMatcher(
            None,
            [each.code for each in earlier.statements],
            [each.code for each in later.statements],
            autojunk=False,
        )
        candidates: list[MergeCandidate | None] = []
        for tag, start, end, later_start, later_end in matcher.get_opcodes():
            earlier_run = earlier.statements[start:end]
            later_run = later.statements[later_start:later_end]
            if tag == MatchedRun.SHARED:
                candidates += [
                    self.pair_candidate(earlier=first, later=second, tries_whole=True)
                    for first, second in zip(earlier_run, later_run, strict=True)
                ]
            elif earlier.is_module and all(
                each.is_import for each in (*earlier_run, *later_run)
            ):
                candidates.append(
                    self.imports_candidate(
                        block=earlier, start=start, end=end, imports=later_run
                    )
                )
            else:
                candidates += [
                    self.pair_candidate(earlier=first, later=second, tries_whole=False)
                    for first, second in self.definition_pairs(
                        earlier=earlier_run, later=later_run
                    )
                ]
        return tuple(candidate for candidate in candidates if candidate is not None)

    @staticmethod
    def definition_pairs(
        *, earlier: tuple[StatementLines, ...], later: tuple[StatementLines, ...]
    ) -> list[tuple[StatementLines, StatementLines]]:
        """
        :param earlier: Statements of the earlier version that differ.
        :param later: The statements of the later version in their place.
        :return: Each earlier definition with the later one of the same kind and name.
        """
        later_definitions = {
            (type(each.statement), each.statement.name): each
            for each in later
            if each.is_definition
        }
        pairs = []
        for each in earlier:
            if not each.is_definition:
                continue
            partner = later_definitions.get((type(each.statement), each.statement.name))
            if partner is not None:
                pairs.append((each, partner))
        return pairs

    def pair_candidate(
        self, *, earlier: StatementLines, later: StatementLines, tries_whole: bool
    ) -> MergeCandidate | None:
        """
        :param earlier: A statement of the earlier version.
        :param later: The statement in its place in the later version.
        :param tries_whole: Whether to try replacing the whole statement first.
        :return: What to try, ``None`` when nothing differs or the two are indented
            differently.
        """
        text = self.later_positions.text_of_lines(first=later.first, end=later.end)
        earlier_text = self.earlier_positions.text_of_lines(
            first=earlier.first, end=earlier.end
        )
        if (
            earlier_text == text
            or earlier.statement.col_offset != later.statement.col_offset
        ):
            return None
        finer: tuple[MergeCandidate, ...] = ()
        if earlier.is_definition and later.is_definition:
            finer = self.block_candidates(
                earlier=StatementBlock.from_definition(definition=earlier.statement),
                later=StatementBlock.from_definition(definition=later.statement),
            )
        whole = self.line_edit(first=earlier.first, end=earlier.end, text=text)
        return MergeCandidate(edit=whole if tries_whole else None, finer=finer)

    def imports_candidate(
        self,
        *,
        block: StatementBlock,
        start: int,
        end: int,
        imports: tuple[StatementLines, ...],
    ) -> MergeCandidate:
        """
        :param block: The earlier module's statements.
        :param start: The index of the first import of the block that differs.
        :param end: The index after the last one, *start* when the block has none.
        :param imports: The imports in their place in the later module, maybe none.
        :return: Replacing the earlier imports by the later ones.
        """
        last_line = block.statements[-1].end
        first = (
            block.statements[start].first
            if start < len(block.statements)
            else last_line
        )
        text = (
            self.later_positions.text_of_lines(
                first=imports[0].first, end=imports[-1].end
            )
            if imports
            else ""
        )
        return MergeCandidate(
            edit=self.line_edit(
                first=first,
                end=block.statements[end - 1].end if end > start else first,
                text=text,
            )
        )

    def line_edit(self, *, first: int, end: int, text: str) -> TextEdit:
        """
        :param first: The first line of the earlier version replaced.
        :param end: The line after the last one replaced, *first* to insert before it.
        :param text: Whole lines replacing them.
        :return: That edit of the earlier version.
        """
        starts = self.earlier_positions.line_starts
        return TextEdit(start=starts[first - 1], end=starts[end - 1], replacement=text)


# %% the merged version


@dataclass(frozen=True, kw_only=True)
class StatementMerge:
    """
    Builds the version of a file taking every mechanical statement change of its head
    version onto a starting version.
    """

    triager: FileTriager
    """
    Judges whether a version differs from the file's base only mechanically.
    """

    change: FileVersions
    """
    The file's change, whose base version every merged version is judged against.
    """

    def merged_text(self, *, start: str) -> str:
        """
        :param start: A version of the file differing from its base only
            mechanically, without its final newline.
        :return: *start* with every statement change of the head version that keeps it
            mechanical, each tried whole before its parts, without its final newline.
        """
        earlier = PythonSource.from_text(text=f"{start}\n")
        later = PythonSource.from_text(text=f"{self.change.head_text}\n")
        positions = SourcePositions(text=earlier.text)
        accepted: tuple[TextEdit, ...] = ()
        for candidate in StatementAlignment(earlier=earlier, later=later).candidates():
            accepted = self.adopted(
                positions=positions, candidate=candidate, accepted=accepted
            )
        return positions.edited(edits=accepted).removesuffix("\n")

    def adopted(
        self,
        *,
        positions: SourcePositions,
        candidate: MergeCandidate,
        accepted: tuple[TextEdit, ...],
    ) -> tuple[TextEdit, ...]:
        """
        :param positions: The version the edits apply to.
        :param candidate: The edit to try.
        :param accepted: The edits taken so far.
        :return: *accepted* with the candidate's edit when it keeps the file mechanical,
            otherwise with those of its finer candidates that do.
        """
        if candidate.edit is not None:
            whole = (*accepted, candidate.edit)
            if self.is_mechanical(
                text=positions.edited(edits=whole).removesuffix("\n")
            ):
                return whole
        for finer in candidate.finer:
            accepted = self.adopted(
                positions=positions, candidate=finer, accepted=accepted
            )
        return accepted

    def is_mechanical(self, *, text: str) -> bool:
        """
        :param text: A version of the file, without its final newline.
        :return: Whether it differs from the file's base only mechanically.
        """
        if text == self.change.base_text:
            return True
        verdict = self.triager.triage(change=replace(self.change, head_text=text))
        return isinstance(verdict, MechanicalFile)
