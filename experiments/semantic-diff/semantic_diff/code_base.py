"""
The Python files of one state between base and head, and places in them.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePosixPath

from basstler.json_model import ValidatedJSONModel

from semantic_diff.definitions import (
    MODULE_ADDRESS,
    AddressedDefinitions,
    Definition,
)
from semantic_diff.identifiers import NameOccurrences
from semantic_diff.source_file import (
    DEFINITION_NODES,
    CharacterEdit,
    CharacterSpan,
    SourceFile,
)

# %% places


class DefinitionPlace(ValidatedJSONModel):
    """
    A function or class of a file, or the module itself.
    """

    file: PurePosixPath
    """
    The file.
    """

    address: str
    """
    The definition's address, empty for the module.
    """

    @property
    def label(self) -> str:
        """
        What a sentence calls it.
        """
        return self.address or self.file.name


class BlockPlace(ValidatedJSONModel):
    """
    A place between the statements of one block.
    """

    file: PurePosixPath
    """
    The file.
    """

    address: str
    """
    The address of the definition holding the block, empty for the module.
    """

    steps: tuple[int | str, ...]
    """
    How to reach the block from the definition: field names and indexes in turn.
    """

    index: int
    """
    The index of the statement the place is before, or the number of statements for the
    end of the block.
    """

    @property
    def holder(self) -> DefinitionPlace:
        """
        The definition holding the block.
        """
        return DefinitionPlace(self.file, self.address)


class WrittenPlace(ValidatedJSONModel):
    """
    Some characters of a file.
    """

    file: PurePosixPath
    """
    The file.
    """

    start: int
    """
    The index of the first character.
    """

    end: int
    """
    The index right after the last one.
    """

    address: str
    """
    The address of the innermost definition holding them, empty for the module.
    """

    @property
    def holder(self) -> DefinitionPlace:
        """
        The definition holding them.
        """
        return DefinitionPlace(self.file, self.address)

    @property
    def span(self) -> CharacterSpan:
        """
        The characters.
        """
        return CharacterSpan(self.start, self.end)


# %% the files


@dataclass(frozen=True)
class CodeBase:
    """
    Python files by their path; every change of it gives a new one.
    """

    files: dict[PurePosixPath, SourceFile]
    """
    The files, by path.
    """

    @cached_property
    def definition_tables(self) -> dict[PurePosixPath, AddressedDefinitions]:
        """
        The definitions of each file that parses, by the file's path.
        """
        return {}

    def definitions(self, path: PurePosixPath) -> AddressedDefinitions | None:
        """
        :param path: A path.
        :return: The definitions of the file there, ``None`` when there is none or it
            does not parse.
        """
        if path not in self.definition_tables:
            source = self.files.get(path)
            if source is None or not source.parses:
                return None
            self.definition_tables[path] = AddressedDefinitions(source)
        return self.definition_tables[path]

    def definition(self, place: DefinitionPlace) -> Definition | None:
        """
        :param place: A place.
        :return: The function or class there, if any.
        """
        table = self.definitions(place.file)
        return table.by_address.get(place.address) if table else None

    def with_file(self, source: SourceFile) -> CodeBase:
        """
        :param source: A new version of a file, or a new file.
        :return: The code with it.
        """
        return self.carry_tables(CodeBase({**self.files, source.path: source}))

    def without_file(self, path: PurePosixPath) -> CodeBase:
        """
        :param path: A file.
        :return: The code without it.
        """
        return self.carry_tables(
            CodeBase({key: one for key, one in self.files.items() if key != path})
        )

    def edited(
        self, edits: dict[PurePosixPath, list[CharacterEdit]]
    ) -> CodeBase | None:
        """
        :param edits: What to replace in each file.
        :return: The code with all of it replaced, ``None`` when a file no longer parses.
        """
        changed = self
        for path, replacements in edits.items():
            source = self.files[path].edited(replacements)
            if not source.parses:
                return None
            changed = changed.with_file(source)
        return changed

    @cached_property
    def occurrence_tables(self) -> dict[PurePosixPath, NameOccurrences]:
        """
        The names each file looked at so far writes.
        """
        return {}

    def occurrences(self, path: PurePosixPath) -> NameOccurrences | None:
        """
        :param path: A path.
        :return: The names the file there writes, ``None`` when there is none or it does
            not parse.
        """
        if path not in self.occurrence_tables:
            table = self.definitions(path)
            if table is None:
                return None
            self.occurrence_tables[path] = NameOccurrences(table)
        return self.occurrence_tables[path]

    def carry_tables(self, changed: CodeBase) -> CodeBase:
        """
        Hand what was read of the unchanged files to another state.

        :param changed: The other state.
        :return: It.
        """
        for own, other in (
            (self.definition_tables, changed.definition_tables),
            (self.occurrence_tables, changed.occurrence_tables),
        ):
            for path, table in own.items():
                if changed.files.get(path) is self.files[path]:
                    other[path] = table
        return changed

    def replaced(self, before: str, after: dict[WrittenPlace, str]) -> CodeBase | None:
        """
        :param before: A text.
        :param after: What replaces it at each place that must hold it, white space
            aside.
        :return: The code with all of them replaced, ``None`` when one place holds
            something else or a file no longer parses.
        """
        edits: dict[PurePosixPath, list[CharacterEdit]] = {}
        for place, text in after.items():
            source = self.files.get(place.file)
            held = source.text[place.start : place.end] if source else None
            if held is None or held.split() != before.split():
                return None
            edits.setdefault(place.file, []).append(CharacterEdit(place.span, text))
        return self.edited(edits)

    # %%% blocks

    def block(self, place: BlockPlace) -> list[ast.stmt] | None:
        """
        :param place: A place in a block.
        :return: The statements of the block, ``None`` when there is no such block.
        """
        table = self.definitions(place.file)
        found = table.node_at(place.address) if table else None
        for step in place.steps:
            if found is None:
                return None
            if isinstance(step, int):
                found = found[step] if step < len(found) else None
            else:
                found = dict(ast.iter_fields(found)).get(step)
        return found if isinstance(found, list) else None

    def insertion_edit(self, place: BlockPlace, text: str) -> CharacterEdit | None:
        """
        :param place: Where to insert.
        :param text: Whole lines, already indented.
        :return: The edit inserting them there, ``None`` when the block is missing or
            stands on the line of its header.
        """
        source = self.files[place.file]
        block = self.block(place)
        if block is None or place.index > len(block):
            return None
        if not block:
            offset = len(source.text) if place.address == MODULE_ADDRESS else None
        elif place.index < len(block):
            offset = source.line_starts[
                source.first_line_with_comments(block[place.index]) - 1
            ]
        else:
            offset = source.line_starts[block[-1].end_lineno]
        if offset is None:
            return None
        before = source.text[:offset]
        lead = "" if not before or before.endswith("\n") else "\n"
        return CharacterEdit(CharacterSpan(offset, offset), lead + text)

    def indentation_in(self, place: BlockPlace) -> int | None:
        """
        :param place: A place in a block.
        :return: How far the block's statements are indented, ``None`` without a block.
        """
        block = self.block(place)
        if not block:
            is_module = place.address == MODULE_ADDRESS and len(place.steps) == 1
            return 0 if is_module else None
        return block[0].col_offset

    def definition_insertion(
        self, place: BlockPlace, text: str
    ) -> dict[PurePosixPath, list[CharacterEdit]] | None:
        """
        :param place: Where to put a definition in an existing file.
        :param text: The lines of the definition, already indented.
        :return: The edits putting it there with the usual blank lines around it,
            ``None`` when it cannot stand there.
        """
        edit = self.insertion_edit(place, text)
        if edit is None:
            return None
        gap = "\n\n" if self.indentation_in(place) == 0 else "\n"
        is_last = place.index == len(self.block(place))
        has_before = bool(self.files[place.file].text[: edit.span.start].strip())
        if is_last:
            written = f"{gap}{edit.text}" if has_before else edit.text
        else:
            written = f"{edit.text}{gap}"
        return {place.file: [CharacterEdit(edit.span, written)]}

    def with_definition(self, place: BlockPlace, text: str) -> CodeBase | None:
        """
        :param place: Where to put a definition; its file is created when missing.
        :param text: The lines of the definition, already indented.
        :return: The code with the definition, ``None`` when it cannot stand there.
        """
        if place.file not in self.files:
            created = SourceFile(place.file, text)
            can_stand = place.address == MODULE_ADDRESS and created.parses
            return self.with_file(created) if can_stand else None
        edits = self.definition_insertion(place, text)
        return None if edits is None else self.edited(edits)

    def lines_of(
        self, path: PurePosixPath, statements: list[ast.stmt], shift: int
    ) -> str:
        """
        :param path: A file.
        :param statements: Consecutive statements of a block of it.
        :param shift: How far to move them sideways.
        :return: Their lines, with the comments right above the first.
        """
        source = self.files[path]
        first = source.first_line_with_comments(statements[0])
        return source.reindented(first, statements[-1].end_lineno, shift)

    def removal_span(self, path: PurePosixPath, statement: ast.stmt) -> CharacterSpan:
        """
        :param path: A file.
        :param statement: A statement of it that shares no line with another one.
        :return: Its lines, with the comments right above and the blank lines above
            those.
        """
        source = self.files[path]
        first = source.first_line_with_comments(statement)
        if isinstance(statement, DEFINITION_NODES):
            while first > 1 and not source.line(first - 1).strip():
                first -= 1
        return CharacterSpan(
            source.line_starts[first - 1], source.line_starts[statement.end_lineno]
        )

    def removal_edits(
        self, path: PurePosixPath, block: list[ast.stmt], removed: list[ast.stmt]
    ) -> list[CharacterEdit] | None:
        """
        :param path: A file.
        :param block: The block holding the statements.
        :param removed: The statements to take out.
        :return: The edits taking them out, with ``pass`` in their place when the block
            would be empty; ``None`` when a line of the block holds two statements.
        """
        source = self.files[path]
        used = [
            number
            for one in block
            for number in {source.first_line_of(one), one.end_lineno}
        ]
        if len(used) != len(set(used)):
            return None
        edits = [
            CharacterEdit(self.removal_span(path, statement), "")
            for statement in removed
        ]
        if len(removed) == len(block) and block is not source.tree.body:
            last = edits[-1]
            edits[-1] = CharacterEdit(last.span, f"{' ' * block[0].col_offset}pass\n")
        return edits
