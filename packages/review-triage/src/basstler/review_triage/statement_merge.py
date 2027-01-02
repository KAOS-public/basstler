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
from basstler.old_and_new import OldAndNew
from basstler.review_triage.comparison import MechanicalFile
from basstler.review_triage.python_source import LineSpan, PythonSource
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

    lines: LineSpan
    """
    Its lines and those between.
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
            last = statement.end_lineno or statement.lineno
            lines.append(
                StatementLines(
                    statement=statement, lines=LineSpan(lower=start, upper=last)
                )
            )
            start = last + 1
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
    An edit worth trying, and those to try in its place when it is not mechanical.
    """

    edit: TextEdit | None
    """
    The edit, ``None`` when only :attr:`nested_candidates` can be tried.
    """

    nested_candidates: tuple[MergeCandidate, ...] = ()
    """
    One for each statement in the body of the definition :attr:`edit` replaces whole.
    """


@dataclass(frozen=True, kw_only=True)
class StatementAlignment:
    """
    Pairs the statements of two versions of a Python file by their code, and lists the
    edits of the earlier version's statements worth trying.
    """

    versions: OldAndNew[PythonSource]
    """
    The earlier version and the later one, each ending in a newline.
    """

    @cached_property
    def old_positions(self) -> SourcePositions:
        """
        The positions in the earlier version's text.
        """
        return SourcePositions(text=self.versions.old.text)

    def candidates(self) -> tuple[MergeCandidate, ...]:
        """
        :return: The edits to try, in the order of the file.
        """
        return self.block_candidates(
            blocks=self.versions.apply_to_each(
                function=lambda version: StatementBlock.from_module(source=version)
            )
        )

    def block_candidates(
        self, *, blocks: OldAndNew[StatementBlock]
    ) -> tuple[MergeCandidate, ...]:
        """
        :param blocks: The blocks in the same place in the two versions.
        :return: The edits of the earlier block's statements to try.
        """
        if not all(block.statements for block in blocks):
            return ()
        codes = blocks.apply_to_each(
            function=lambda block: [each.code for each in block.statements]
        )
        matcher = SequenceMatcher(None, codes.old, codes.new, autojunk=False)
        candidates: list[MergeCandidate | None] = []
        for tag, start, end, new_start, new_end in matcher.get_opcodes():
            runs = OldAndNew(
                old=blocks.old.statements[start:end],
                new=blocks.new.statements[new_start:new_end],
            )
            if tag == MatchedRun.SHARED:
                candidates += [
                    self.pair_candidate(statements=OldAndNew(old=old, new=new))
                    for old, new in zip(*runs, strict=True)
                ]
            elif blocks.old.is_module and all(
                each.is_import for run in runs for each in run
            ):
                candidates.append(
                    self.imports_candidate(
                        block=blocks.old, replaced=range(start, end), imports=runs.new
                    )
                )
            else:
                candidates += self.differing_definition_candidates(runs=runs)
        return tuple(candidate for candidate in candidates if candidate is not None)

    def differing_definition_candidates(
        self, *, runs: OldAndNew[tuple[StatementLines, ...]]
    ) -> list[MergeCandidate]:
        """
        :param runs: The statements in the same place in the two versions, which differ.
        :return: What to try within each definition both runs hold, none of them
            replaced whole.
        """
        candidates = [
            self.pair_candidate(statements=definitions)
            for definitions in self.definition_pairs(runs=runs)
        ]
        return [
            replace(candidate, edit=None)
            for candidate in candidates
            if candidate is not None
        ]

    @staticmethod
    def definition_pairs(
        *, runs: OldAndNew[tuple[StatementLines, ...]]
    ) -> list[OldAndNew[StatementLines]]:
        """
        :param runs: The statements in the same place in the two versions, which differ.
        :return: Each earlier definition with the later one of the same kind and name.
        """
        new_definitions = {
            (type(each.statement), each.statement.name): each
            for each in runs.new
            if each.is_definition
        }
        pairs = []
        for each in runs.old:
            if not each.is_definition:
                continue
            partner = new_definitions.get((type(each.statement), each.statement.name))
            if partner is not None:
                pairs.append(OldAndNew(old=each, new=partner))
        return pairs

    def pair_candidate(
        self, *, statements: OldAndNew[StatementLines]
    ) -> MergeCandidate | None:
        """
        :param statements: The statements in the same place in the two versions.
        :return: Replacing the whole statement, or else what it holds, ``None`` when
            nothing differs or the two are indented differently.
        """
        old, new = statements
        text = self.versions.new.lines_of(span=new.lines)
        if (
            self.versions.old.lines_of(span=old.lines) == text
            or old.statement.col_offset != new.statement.col_offset
        ):
            return None
        nested: tuple[MergeCandidate, ...] = ()
        if old.is_definition and new.is_definition:
            nested = self.block_candidates(
                blocks=statements.apply_to_each(
                    function=lambda each: StatementBlock.from_definition(
                        definition=each.statement
                    )
                )
            )
        return MergeCandidate(
            edit=self.line_edit(span=old.lines, text=text), nested_candidates=nested
        )

    def imports_candidate(
        self,
        *,
        block: StatementBlock,
        replaced: range,
        imports: tuple[StatementLines, ...],
    ) -> MergeCandidate:
        """
        :param block: The earlier module's statements.
        :param replaced: The indices of the imports of the block that differ, empty at
            the place the later module's are added.
        :param imports: The imports in their place in the later module, maybe none.
        :return: Replacing the earlier imports by the later ones.
        """
        first = (
            block.statements[replaced.start].lines.lower
            if replaced.start < len(block.statements)
            else block.statements[-1].lines.upper + 1
        )
        last = block.statements[replaced[-1]].lines.upper if replaced else first - 1
        text = (
            self.versions.new.lines_of(
                span=LineSpan(
                    lower=imports[0].lines.lower, upper=imports[-1].lines.upper
                )
            )
            if imports
            else ""
        )
        return MergeCandidate(
            edit=self.line_edit(span=LineSpan(lower=first, upper=last), text=text)
        )

    def line_edit(self, *, span: LineSpan, text: str) -> TextEdit:
        """
        :param span: The lines of the earlier version replaced; one whose upper line is
            right above its lower one inserts between the two.
        :param text: Whole lines replacing them.
        :return: That edit of the earlier version.
        """
        starts = self.old_positions.line_starts
        return TextEdit(
            start=starts[span.lower - 1], end=starts[span.upper], replacement=text
        )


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
        alignment = StatementAlignment(
            versions=OldAndNew(old=start, new=self.change.texts.head).apply_to_each(
                function=lambda text: PythonSource.from_text(text=f"{text}\n")
            )
        )
        positions = alignment.old_positions
        accepted: tuple[TextEdit, ...] = ()
        for candidate in alignment.candidates():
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
            otherwise with those of its nested candidates that do.
        """
        if candidate.edit is not None:
            whole = (*accepted, candidate.edit)
            if self.is_mechanical(
                text=positions.edited(edits=whole).removesuffix("\n")
            ):
                return whole
        for nested in candidate.nested_candidates:
            accepted = self.adopted(
                positions=positions, candidate=nested, accepted=accepted
            )
        return accepted

    def is_mechanical(self, *, text: str) -> bool:
        """
        :param text: A version of the file, without its final newline.
        :return: Whether it differs from the file's base only mechanically.
        """
        if text == self.change.texts.base:
            return True
        verdict = self.triager.triage(
            change=replace(self.change, texts=replace(self.change.texts, head=text))
        )
        return isinstance(verdict, MechanicalFile)
