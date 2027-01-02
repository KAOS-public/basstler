"""
Renaming, in a file's base version, only the occurrences of a renamed definition's old
name that are proven to refer to that definition.
"""

from __future__ import annotations

import io
import tokenize
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import PurePosixPath

from basstler.git.commit_range import FileVersions
from basstler.old_and_new import OldAndNew
from basstler.regular_expression import RegularExpression
from basstler.review_triage.commit_tree import PythonFileName
from basstler.review_triage.definitions import (
    Definition,
    DefinitionIndex,
    DefinitionReader,
    FunctionDefinition,
)
from basstler.review_triage.markdown_document import MarkdownCode
from basstler.review_triage.member_resolver import MemberResolver
from basstler.review_triage.name_scopes import ImportedMember
from basstler.review_triage.occurrence_search import OccurrenceSearch
from basstler.review_triage.python_source import PythonSource
from basstler.review_triage.referents import ModuleNames
from basstler.review_triage.renames import (
    AttributeMove,
    BindingRename,
    MemberRename,
    ModuleMember,
    Rename,
    RenameDecisions,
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

    respelled_imports: RenameMap = RenameMap()
    """
    The modules the renamed members it uses are imported from instead, for those that
    also moved.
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

    renamed_definitions: dict[str, tuple[Definition, ...]] = field(
        default_factory=dict, compare=False, repr=False
    )
    """
    The definitions of each base file asked for so far, read from its renamed version,
    by the file's key.
    """

    def renamed_base(self, *, change: FileVersions) -> RenamedBase:
        """
        :param change: A Python file the pull request changes, present in the base
            commit.
        :return: Its base version with the proven occurrences renamed.
        """
        return self.renamed_file(
            path=change.previous_path or change.path, text=change.texts.base
        )

    def renamed_file(self, *, path: PurePosixPath, text: str) -> RenamedBase:
        """
        :param path: The path of a Python file of the base commit.
        :param text: Its base version.
        :return: Its base version with the proven occurrences renamed.
        """
        return self.renamed_code(
            text=text,
            code=text,
            module=self.resolver.modules.module_path(path=path),
            is_package=path.name == PythonFileName.PACKAGE_INITIALIZER,
        )

    def renamed_definition(
        self, *, definition: FunctionDefinition, definitions: DefinitionIndex
    ) -> FunctionDefinition:
        """
        :param definition: A definition the base commit's index read.
        :param definitions: That index.
        :return: The same definition read from its file's base version with the proven
            occurrences renamed; *definition* itself when that version is not read.
        """
        place = definitions.place_of(definition=definition)
        if place is None:
            return definition
        if place.file not in self.renamed_definitions:
            text = self.resolver.modules.texts_of(files=(place.file,))[place.file]
            renamed = self.renamed_file(
                path=self.resolver.modules.path_of(file=place.file), text=text
            )
            self.renamed_definitions[place.file] = tuple(
                DefinitionReader(
                    source=PythonSource.from_text(text=renamed.text)
                ).definitions()
            )
        return self.renamed_definitions[place.file][place.number]

    def renamed_documentation(self, *, change: FileVersions) -> RenamedBase:
        """
        :param change: A Markdown file the pull request changes, present in the base
            commit.
        :return: Its base version with the proven occurrences in its python code
            blocks renamed, the blocks read as one module run in order.
        """
        text = change.texts.base
        return self.renamed_code(
            text=text,
            code=MarkdownCode(text=text).module_text,
            module="",
            is_package=False,
        )

    def renamed_code(
        self, *, text: str, code: str, module: str, is_package: bool
    ) -> RenamedBase:
        """
        :param text: A file's base version.
        :param code: Its Python code, each character at its offset in *text*.
        :param module: The dotted path of the module the code is.
        :param is_package: Whether the module is a package initializer.
        :return: *text* with the proven occurrences in *code* renamed.
        """
        mentioned = [
            rename
            for rename in self.renames
            if RegularExpression.whole_word(text=rename.old_name)
            .compiled()
            .search(code)
        ]
        if not mentioned:
            return RenamedBase(text=text)
        names = ModuleNames.from_text(module=module, text=code, is_package=is_package)
        if not names.source.parses:
            return RenamedBase(text=text)
        tokens = tuple(tokenize.generate_tokens(io.StringIO(code).readline))
        used_names = frozenset(
            token.string for token in tokens if token.type == tokenize.NAME
        )
        renames: dict[str, tuple[BindingRename, ...]] = {}
        moves: dict[str, tuple[AttributeMove, ...]] = {}
        for rename in mentioned:
            old = rename.old_name
            if isinstance(rename, AttributeMove):
                moves[old] = (*moves.get(old, ()), rename)
            elif rename.new_name not in used_names:
                renames[old] = (*renames.get(old, ()), rename)
        if not renames and not moves:
            return RenamedBase(text=text)
        positions = SourcePositions(text=code)
        search = OccurrenceSearch(
            resolver=self.resolver,
            names=names,
            renames=renames,
            positions=positions,
            attribute_moves=moves,
            used_names=used_names,
        )
        renaming_edits = search.search()
        edits = [*renaming_edits, *search.move_edits]
        if self.stops_reading_shared_import(
            names=names,
            renamed_code=positions.edited(edits=edits),
            is_package=is_package,
            applied_attribute_moves=search.applied_attribute_moves,
        ):
            return RenamedBase(text=text)
        prose_renames = self.prose_renames(
            tokens=tokens,
            positions=positions,
            code_edits=renaming_edits,
            renames=renames,
        )
        return RenamedBase(
            text=SourcePositions(text=text).edited(edits=edits),
            prose_renames=RenameMap.from_decisions(
                decisions=[
                    RenameDecisions(accepted=prose_renames.renames),
                    RenameDecisions(
                        accepted=tuple(
                            move.prose_rename for move in search.applied_attribute_moves
                        )
                    ),
                ]
            ),
            respelled_imports=RenameMap(
                renames=tuple(
                    respelled
                    for applied in renames.values()
                    for rename in applied
                    if isinstance(rename, MemberRename)
                    and (respelled := rename.respelled_import) is not None
                )
            ),
        )

    def stops_reading_shared_import(
        self,
        *,
        names: ModuleNames,
        renamed_code: str,
        is_package: bool,
        applied_attribute_moves: list[AttributeMove],
    ) -> bool:
        """
        :param names: A file's base version.
        :param renamed_code: Its code once the attribute moves are followed.
        :param is_package: Whether it is a package initializer.
        :param applied_attribute_moves: The attribute moves followed in it.
        :return: Whether it then no longer reads an old class that others may import
            from it: from any package initializer, or as a module of the commit does.
        """
        if not applied_attribute_moves or not names.module:
            return False
        still_read = PythonSource.from_text(text=renamed_code).referenced_names(
            renames=RenameMap()
        )
        old_owners = {move.definition.owner for move in applied_attribute_moves}
        unread = [
            name
            for name, bindings in names.scope.bindings.items()
            if name not in still_read
            and any(isinstance(binding, ImportedMember) for binding in bindings)
            and self.resolver.top_level_referent(names=names, name=name) in old_owners
        ]
        return any(
            is_package
            or self.resolver.is_imported_elsewhere(
                member=ModuleMember(module=names.module, member_name=name)
            )
            for name in unread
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
