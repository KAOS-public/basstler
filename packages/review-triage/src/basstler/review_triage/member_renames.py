"""
Renaming, in a file's base version, only the occurrences of a renamed definition's old
name that are proven to refer to that definition.
"""

from __future__ import annotations

import io
import tokenize
from dataclasses import dataclass

from basstler.git.commit_range import FileVersions
from basstler.regular_expression import RegularExpression
from basstler.review_triage.commit_tree import PythonFileName
from basstler.review_triage.member_resolver import MemberResolver
from basstler.review_triage.occurrence_search import OccurrenceSearch
from basstler.review_triage.referents import ModuleNames
from basstler.review_triage.renames import (
    BindingRename,
    Rename,
    RenameMap,
)
from basstler.review_triage.source_positions import SourcePositions, TextEdit

# %% renaming a file's base version


@dataclass(frozen=True, kw_only=True)
class RenamedBase:
    """
    A file's base version with the occurrences in its code proven to refer to a renamed
    member renamed.
    """

    text: str
    """
    The base version, renamed.
    """

    prose_renames: RenameMap = RenameMap()
    """
    The old names its docstrings and comments may keep or rename: those every
    occurrence of which in its code is proven to refer to one renamed member.
    """


@dataclass(frozen=True, kw_only=True)
class MemberRenamer:
    """
    Renames, in a file's base version, every occurrence of a renamed module or class
    member's old name proven to refer to that member, and nothing else.
    """

    renames: tuple[BindingRename, ...]
    """
    The module and class members the pull request renames.
    """

    resolver: MemberResolver
    """
    What the base commit's names refer to.
    """

    def renamed_base(self, *, change: FileVersions) -> RenamedBase:
        """
        :param change: A Python file the pull request changes, present in the base
            commit.
        :return: Its base version with the proven occurrences renamed.
        """
        text = change.base_text
        mentioned = [
            rename
            for rename in self.renames
            if RegularExpression.whole_word(text=rename.old_name)
            .compiled()
            .search(text)
        ]
        if not mentioned:
            return RenamedBase(text=text)
        path = change.previous_path or change.path
        names = ModuleNames.from_text(
            module=self.resolver.modules.module_path(path=path),
            text=text,
            is_package=path.name == PythonFileName.PACKAGE_INITIALIZER,
        )
        if not names.source.parses:
            return RenamedBase(text=text)
        tokens = tuple(tokenize.generate_tokens(io.StringIO(text).readline))
        used_names = {token.string for token in tokens if token.type == tokenize.NAME}
        renames: dict[str, tuple[BindingRename, ...]] = {}
        for rename in mentioned:
            if rename.new_name not in used_names:
                old = rename.old_name
                renames[old] = (*renames.get(old, ()), rename)
        if not renames:
            return RenamedBase(text=text)
        positions = SourcePositions(text=text)
        edits = OccurrenceSearch(
            resolver=self.resolver, names=names, renames=renames, positions=positions
        ).search()
        return RenamedBase(
            text=self.edited(text=text, edits=edits),
            prose_renames=self.prose_renames(
                tokens=tokens, positions=positions, code_edits=edits, renames=renames
            ),
        )

    @staticmethod
    def prose_renames(
        *,
        tokens: tuple[tokenize.TokenInfo, ...],
        positions: SourcePositions,
        code_edits: list[TextEdit],
        renames: dict[str, tuple[BindingRename, ...]],
    ) -> RenameMap:
        """
        :param tokens: The file's tokens.
        :param positions: Its positions.
        :param code_edits: The occurrences in its code proven to refer to a renamed
            member.
        :param renames: The renames applied to it, by their old name.
        :return: The renames of the old names every occurrence of which in the code is
            proven to refer to one member.
        """
        renamed = {edit.start: edit for edit in code_edits}
        replacements: dict[str, str] = {}
        excluded: set[str] = set()
        for token in tokens:
            if token.type != tokenize.NAME:
                continue
            edit = renamed.get(positions.token_offset(position=token.start))
            if edit is None or replacements.get(token.string, edit.replacement) != (
                edit.replacement
            ):
                excluded.add(token.string)
            else:
                replacements[token.string] = edit.replacement
        return RenameMap(
            renames=tuple(
                Rename(
                    old=old,
                    new=new,
                    found_by=next(
                        rename.found_by
                        for rename in renames[old]
                        if rename.new_name == new
                    ),
                )
                for old, new in sorted(replacements.items())
                if old not in excluded
            )
        )

    @staticmethod
    def edited(*, text: str, edits: list[TextEdit]) -> str:
        """
        :param text: A file's content.
        :param edits: Runs of it to replace, none overlapping another.
        :return: The content with every run replaced.
        """
        for edit in sorted(edits, key=lambda edit: edit.start, reverse=True):
            text = text[: edit.start] + edit.replacement + text[edit.end :]
        return text
