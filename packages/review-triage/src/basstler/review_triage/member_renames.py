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
class SearchedCode:
    """
    The Python code of a file's base version, searched for renamed definitions.
    """

    text: str
    """
    The file's base version.
    """

    code: str
    """
    Its Python code, each character at its offset in :attr:`text`.
    """

    module: str
    """
    The dotted path of the module the code is, empty when it is none.
    """

    is_package: bool
    """
    Whether the module is a package initializer.
    """

    @cached_property
    def names(self) -> ModuleNames:
        """
        The names the code binds.
        """
        return ModuleNames.from_text(
            module=self.module, text=self.code, is_package=self.is_package
        )

    @cached_property
    def positions(self) -> SourcePositions:
        """
        The positions in the code.
        """
        return SourcePositions(text=self.code)

    @cached_property
    def name_tokens(self) -> tuple[tokenize.TokenInfo, ...]:
        """
        The tokens of the code that spell a name, in the order of the file.
        """
        return tuple(
            token
            for token in tokenize.generate_tokens(io.StringIO(self.code).readline)
            if token.type == tokenize.NAME
        )

    @cached_property
    def used_names(self) -> frozenset[str]:
        """
        Every name the code spells.
        """
        return frozenset(token.string for token in self.name_tokens)

    def mentions(self, *, rename: BindingRename) -> bool:
        """
        :param rename: The rename of a definition.
        :return: Whether the code holds the definition's old name as a whole word.
        """
        old_name = RegularExpression.whole_word(text=rename.unqualified_names.old)
        return old_name.compiled().search(self.code) is not None


@dataclass(frozen=True, kw_only=True)
class SearchedRenames:
    """
    The renames of definitions worth searching one file's code for.
    """

    renames: dict[str, tuple[BindingRename, ...]]
    """
    The renames giving a definition a new name the code does not use yet, by its old
    name.
    """

    attribute_moves: dict[str, tuple[AttributeMove, ...]]
    """
    The attribute moves, by the attribute's name.
    """

    @classmethod
    def from_mentioned(
        cls, *, mentioned: tuple[BindingRename, ...], code: SearchedCode
    ) -> SearchedRenames:
        """
        :param mentioned: The renames whose old name the code mentions.
        :param code: The code.
        :return: Those to search it for.
        """
        renames: dict[str, tuple[BindingRename, ...]] = {}
        moves: dict[str, tuple[AttributeMove, ...]] = {}
        for rename in mentioned:
            names = rename.unqualified_names
            if isinstance(rename, AttributeMove):
                moves[names.old] = (*moves.get(names.old, ()), rename)
            elif names.new not in code.used_names:
                renames[names.old] = (*renames.get(names.old, ()), rename)
        return cls(renames=renames, attribute_moves=moves)

    @property
    def respelled_imports(self) -> RenameMap:
        """
        The modules its renamed members are imported from instead, for those that also
        moved.
        """
        return RenameMap(
            renames=tuple(
                respelled
                for applied in self.renames.values()
                for rename in applied
                if isinstance(rename, MemberRename)
                and (respelled := rename.respelled_import) is not None
            )
        )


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
        return self.renamed_file(path=change.paths.old, text=change.texts.base)

    def renamed_file(self, *, path: PurePosixPath, text: str) -> RenamedBase:
        """
        :param path: The path of a Python file of the base commit.
        :param text: Its base version.
        :return: Its base version with the proven occurrences renamed.
        """
        return self.renamed_code(
            code=SearchedCode(
                text=text,
                code=text,
                module=self.resolver.modules.module_path(path=path),
                is_package=path.name == PythonFileName.PACKAGE_INITIALIZER,
            )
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
            code=SearchedCode(
                text=text,
                code=MarkdownCode(text=text).module_text,
                module="",
                is_package=False,
            )
        )

    def renamed_code(self, *, code: SearchedCode) -> RenamedBase:
        """
        :param code: The code of a file's base version.
        :return: That version with the proven occurrences in its code renamed.
        """
        mentioned = tuple(
            rename for rename in self.renames if code.mentions(rename=rename)
        )
        if not mentioned or not code.names.source.parses:
            return RenamedBase(text=code.text)
        searched = SearchedRenames.from_mentioned(mentioned=mentioned, code=code)
        if not searched.renames and not searched.attribute_moves:
            return RenamedBase(text=code.text)
        search = OccurrenceSearch(
            resolver=self.resolver,
            names=code.names,
            renames=searched.renames,
            positions=code.positions,
            attribute_moves=searched.attribute_moves,
            used_names=code.used_names,
        )
        renaming_edits = search.search()
        edits = [*renaming_edits, *search.move_edits]
        if self.stops_reading_shared_import(
            code=code,
            edits=edits,
            applied_attribute_moves=search.applied_attribute_moves,
        ):
            return RenamedBase(text=code.text)
        prose_renames = self.prose_renames(
            code=code, code_edits=renaming_edits, renames=searched.renames
        )
        return RenamedBase(
            text=SourcePositions(text=code.text).edited(edits=edits),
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
            respelled_imports=searched.respelled_imports,
        )

    def stops_reading_shared_import(
        self,
        *,
        code: SearchedCode,
        edits: list[TextEdit],
        applied_attribute_moves: list[AttributeMove],
    ) -> bool:
        """
        :param code: The code of a file's base version.
        :param edits: What follows the renames and the attribute moves in it.
        :param applied_attribute_moves: The attribute moves followed in it.
        :return: Whether it then no longer reads an old class that others may import
            from it: from any package initializer, or as a module of the commit does.
        """
        names = code.names
        if not applied_attribute_moves or not names.module:
            return False
        renamed_code = code.positions.edited(edits=edits)
        still_read = PythonSource.from_text(text=renamed_code).referenced_names(
            renames=RenameMap()
        )
        old_owners = {move.definitions.old.owner for move in applied_attribute_moves}
        unread = [
            name
            for name, bindings in names.scope.bindings.items()
            if name not in still_read
            and any(isinstance(binding, ImportedMember) for binding in bindings)
            and self.resolver.top_level_referent(names=names, name=name) in old_owners
        ]
        return any(
            code.is_package
            or self.resolver.is_imported_elsewhere(
                member=ModuleMember(module=names.module, member_name=name)
            )
            for name in unread
        )

    @staticmethod
    def prose_renames(
        *,
        code: SearchedCode,
        code_edits: list[TextEdit],
        renames: dict[str, tuple[BindingRename, ...]],
    ) -> RenameMap:
        """
        :param code: The code of a file's base version.
        :param code_edits: The occurrences in its code proven to refer to a renamed
            member.
        :param renames: The renames applied to it, by their old name.
        :return: The renames of the old names every occurrence of which in the code is
            proven to refer to one member.
        """
        renamed = {edit.start: edit for edit in code_edits}
        replacements: dict[str, str] = {}
        excluded: set[str] = set()
        for token in code.name_tokens:
            edit = renamed.get(code.positions.token_offset(position=token.start))
            if edit is None or replacements.get(token.string, edit.replacement) != (
                edit.replacement
            ):
                excluded.add(token.string)
            else:
                replacements[token.string] = edit.replacement
        return RenameMap(
            renames=tuple(
                Rename(
                    identifiers=OldAndNew(old=old, new=new),
                    found_by=next(
                        rename.found_by
                        for rename in renames[old]
                        if rename.unqualified_names.new == new
                    ),
                )
                for old, new in sorted(replacements.items())
                if old not in excluded
            )
        )
