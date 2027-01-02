"""
Finding the definitions a pull request moves from one module to another, as renames of
their dotted paths, and judging the modules they move between.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass, replace

from basstler.git.base_and_head import BaseAndHead
from basstler.class_property import classproperty
from basstler.old_and_new import OldAndNew
from basstler.review_triage.commit_tree import (
    PythonFileName,
    CommitModules,
)
from basstler.review_triage.comparison import (
    ChangeKind,
    ChangeKinds,
    FileVersions,
    JudgmentContext,
    MechanicalChange,
)
from basstler.review_triage.definition_succession import DefinitionSuccession
from basstler.review_triage.detection import RenameDetection
from basstler.review_triage.keyword_arguments import KeywordArgumentComparison
from basstler.review_triage.moved_definitions import MovedDefinition, MovedDefinitions
from basstler.github.pull_request_changes import PullRequestChanges
from basstler.review_triage.python_source import LineSpan, PythonSource
from basstler.review_triage.rename_sources import RenameSource
from basstler.review_triage.renames import (
    DOTTED_NAME_SEPARATOR,
    DottedPath,
    MemberRename,
    ModuleMember,
    Rename,
    RenameCandidates,
    RenameDecisions,
    RenameMap,
)
from basstler.locations import FileSuffix

# %% detection


@dataclass(frozen=True, kw_only=True)
class DefinitionTurnover:
    """
    The definitions the modules of a pull request lose and gain.
    """

    removed: list[ModuleMember]
    """
    The definitions that left a module the head commit keeps.
    """

    gaining_modules: dict[str, list[str]]
    """
    The modules newly defining each name.
    """

    succession: DefinitionSuccession
    """
    Which added definition carries on each removed one.
    """


@dataclass(frozen=True, kw_only=True)
class DefinitionMoveDetection(RenameSource):
    """
    Detects a top-level definition that leaves a module the head commit keeps for
    another module, as a rename of its dotted path, unless the code of another added
    definition carries it on.
    """

    @classproperty
    def finds_moves(cls) -> bool:
        """
        :meth:`RenameSource.finds_moves`: a moved file or definition leaves no name to
        judge.
        """
        return True

    @classproperty
    def label(cls) -> str:
        return "definition move"

    def decisions(self, *, changes: PullRequestChanges) -> RenameDecisions:
        base, head = CommitModules.from_trees(trees=changes.commits.trees)
        modules = [
            change
            for change in changes.files
            if change.path.suffix == FileSuffix.PYTHON
            and PythonSource.every_version_parses(change=change)
        ]
        gained: dict[str, list[str]] = {}
        for change in modules:
            for name in self.added_names(change=change):
                gained.setdefault(name, []).append(head.module_path(path=change.path))
        removed = [
            definition
            for change in modules
            for definition in self.removed_definitions(change=change, base=base)
            if DOTTED_NAME_SEPARATOR in definition.module
        ]
        turnover = DefinitionTurnover(
            removed=removed,
            gaining_modules=gained,
            succession=DefinitionSuccession.from_changes(changes=changes),
        )
        renames: list[Rename] = [
            *self.moves_keeping_name(turnover=turnover),
            *self.moves_giving_new_name(
                turnover=turnover,
                candidates=RenameDetection.candidates(changes=changes),
            ),
        ]
        return RenameDecisions(
            accepted=tuple(sorted(renames, key=lambda rename: rename.identifiers.old))
        )

    def moves_keeping_name(self, *, turnover: DefinitionTurnover) -> Iterator[Rename]:
        """
        :param turnover: The definitions the pull request's modules lose and gain.
        :return: The moves of a definition to the one module newly defining its name,
            where the code of neither pairs it with another definition.
        """
        for definition in turnover.removed:
            new_modules = turnover.gaining_modules.get(definition.member_name, [])
            if len(new_modules) != 1:
                continue
            moved = replace(definition, module=new_modules[0])
            if turnover.succession.is_uncontested(removed=definition, added=moved):
                yield Rename(
                    identifiers=OldAndNew(
                        old=definition.dotted_path, new=moved.dotted_path
                    ),
                    found_by=self,
                )

    def moves_giving_new_name(
        self, *, turnover: DefinitionTurnover, candidates: RenameCandidates
    ) -> Iterator[MemberRename]:
        """
        :param turnover: The definitions the pull request's modules lose and gain.
        :param candidates: Every substitution the pull request's diff makes.
        :return: The moves of a definition to another module under a new name, where
            its successor's code and the diff's substitutions both say so.
        """
        new_names = candidates.dominant_pairs(
            identifiers=OldAndNew(
                old=frozenset(
                    definition.member_name for definition in turnover.removed
                ),
                new=frozenset(turnover.gaining_modules),
            )
        )
        for definition in turnover.removed:
            successor = turnover.succession.successors.get(definition)
            if (
                successor is not None
                and successor.module != definition.module
                and successor.member_name == new_names.get(definition.member_name)
            ):
                yield MemberRename(
                    identifiers=OldAndNew(
                        old=definition.dotted_path, new=successor.dotted_path
                    ),
                    found_by=self,
                )

    def moved_definitions(
        self, *, changes: PullRequestChanges, renames: RenameMap
    ) -> MovedDefinitions:
        """
        :param changes: A pull request and the files it changes.
        :param renames: The renames applied in judging its files.
        :return: The definitions those renames move between modules it changes.
        """
        base, head = CommitModules.from_trees(trees=changes.commits.trees)
        modules = [
            change
            for change in changes.files
            if change.path.suffix == FileSuffix.PYTHON
            and change.texts.head is not None
            and PythonSource.every_version_parses(change=change)
        ]
        sources: dict[str, list[FileVersions]] = {}
        targets: dict[str, list[FileVersions]] = {}
        for change in modules:
            if change.texts.base is not None:
                module = base.module_path(path=change.paths.old)
                sources.setdefault(module, []).append(change)
            targets.setdefault(head.module_path(path=change.path), []).append(change)
        moved = []
        moves = [
            rename
            for rename in renames.renames
            if isinstance(rename.found_by, DefinitionMoveDetection)
        ]
        for rename in moves:
            members = rename.identifiers.apply_to_each(
                function=lambda identifier: ModuleMember.from_dotted_path(
                    dotted_path=identifier
                )
            )
            source = next(
                (
                    candidate
                    for candidate in sources.get(members.old.module, [])
                    if members.old.member_name
                    in PythonSource.from_text(text=candidate.texts.base).defined_names
                ),
                None,
            )
            target = next(
                (
                    candidate
                    for candidate in targets.get(members.new.module, [])
                    if members.new.member_name
                    in PythonSource.from_text(text=candidate.texts.head).defined_names
                ),
                None,
            )
            if source is None or target is None:
                continue
            moved.append(
                MovedDefinition(
                    file_paths=OldAndNew(old=source.paths.old, new=target.paths.new),
                    source_text=source.texts.base,
                    source_package=base.package(path=source.paths.old),
                    dotted_paths=rename.identifiers.apply_to_each(
                        function=lambda identifier: DottedPath.parse(text=identifier)
                    ),
                )
            )
        return MovedDefinitions(definitions=tuple(moved))

    @staticmethod
    def added_names(*, change: FileVersions) -> frozenset[str]:
        """
        :param change: A changed module.
        :return: The names its head version defines and its base version did not.
        """
        if change.texts.head is None:
            return frozenset()
        head_names = PythonSource.from_text(text=change.texts.head).defined_names
        if change.texts.base is None:
            return head_names
        return head_names - PythonSource.from_text(text=change.texts.base).defined_names

    @staticmethod
    def removed_definitions(
        *, change: FileVersions, base: CommitModules
    ) -> Iterator[ModuleMember]:
        """
        :param change: A changed module.
        :param base: The base commit.
        :return: Each definition of its base version whose name its head version no
            longer defines.
        """
        if change.texts.base is None or change.texts.head is None:
            return
        module = base.module_path(path=change.paths.old)
        removed = (
            PythonSource.from_text(text=change.texts.base).defined_names
            - PythonSource.from_text(text=change.texts.head).defined_names
        )
        for name in sorted(removed):
            yield ModuleMember(module=module, member_name=name)


# %% judging the modules definitions move between


@dataclass(frozen=True, kw_only=True)
class ModuleMoves:
    """
    The definitions moving into and out of one module.
    """

    arriving: tuple[MovedDefinition, ...]
    """
    The definitions moving into it.
    """

    leaving: tuple[MovedDefinition, ...]
    """
    The definitions moving out of it.
    """

    @property
    def kinds(self) -> ChangeKinds:
        """
        The directions definitions move in, empty when none moves.
        """
        moved = {
            MechanicalChange.DEFINITIONS_MOVED_IN: self.arriving,
            MechanicalChange.DEFINITIONS_MOVED_OUT: self.leaving,
        }
        return frozenset(kind for kind, definitions in moved.items() if definitions)

    def allowed_sources(self, *, name: str, renames: RenameMap) -> frozenset[str]:
        """
        :param name: A name only the module's head version imports.
        :param renames: The renames the pull request makes throughout.
        :return: Where it may be imported from: where a definition of that name left
            to, and what the module an arriving definition left binds it to.
        """
        allowed = {
            definition.dotted_paths.new.text
            for definition in self.leaving
            if definition.unqualified_names.new == name
        }
        for definition in self.arriving:
            source = definition.source
            allowed |= source.name_bindings(renames=renames).sources_of(bound_name=name)
            if name in source.defined_names:
                allowed.add(
                    renames.renamed_identifier(
                        identifier=definition.dotted_paths.old.parent.member(
                            name=name
                        ).text
                    )
                )
        return frozenset(allowed)


@dataclass(frozen=True, kw_only=True)
class DefinitionMoveComparison(KeywordArgumentComparison):
    """
    Judges a module that definitions move into or out of by what is left once they are
    taken out, and any other Python file as :class:`KeywordArgumentComparison` does.
    """

    @classproperty
    def kinds(cls) -> ChangeKinds:
        """
        :attr:`KeywordArgumentComparison.kinds`, and definitions moved in or out.
        """
        return KeywordArgumentComparison.kinds | {
            MechanicalChange.DEFINITIONS_MOVED_IN,
            MechanicalChange.DEFINITIONS_MOVED_OUT,
        }

    @classmethod
    def applies(cls, *, change: FileVersions) -> bool:
        """
        :meth:`PythonComparison.applies`, and an added Python module other than a
        package initializer.
        """
        return super().applies(change=change) or (
            change.texts.base is None
            and change.texts.head is not None
            and change.path.suffix == FileSuffix.PYTHON
            and change.path.name != PythonFileName.PACKAGE_INITIALIZER
        )

    def changes(
        self, *, change: FileVersions, context: JudgmentContext
    ) -> ChangeKinds | None:
        """
        :meth:`PythonComparison.changes`, a module definitions move into or out of
        judged by what is left once they are taken out.
        """
        moves = ModuleMoves(
            arriving=context.moved_definitions.arriving_at(path=change.path),
            leaving=context.moved_definitions.leaving(path=change.paths.old),
        )
        if not moves.kinds and change.texts.base is None:
            return None
        if not moves.kinds:
            return super().changes(change=change, context=context)
        base, head = context.sources_of(change=change)
        remainders = BaseAndHead(
            base=base.empty_lines(
                spans=self.spans(
                    source=base,
                    names=[
                        definition.name_in(source_version=base)
                        for definition in moves.leaving
                    ],
                    other_version=head,
                )
            ),
            head=head.empty_lines(
                spans=self.spans(
                    source=head,
                    names=[
                        definition.unqualified_names.new
                        for definition in moves.arriving
                    ],
                    other_version=base,
                )
            ),
        )
        arrival_kinds = self.arrival_changes(
            head=head, arriving=moves.arriving, context=context
        )
        if arrival_kinds is None or not self.imports_only_moved_names(
            remainders=remainders,
            moves=moves,
            renames=context.renames,
        ):
            return None
        rest_kinds = self.rest_changes(
            remainders=remainders,
            change=change,
            context=context,
        )
        if rest_kinds is None:
            return None
        return arrival_kinds | rest_kinds | moves.kinds

    @staticmethod
    def spans(
        *, source: PythonSource, names: list[str], other_version: PythonSource
    ) -> tuple[LineSpan, ...]:
        """
        :param source: One version of a module.
        :param names: The names of definitions it holds that the other version does
            not.
        :param other_version: The module's other version.
        :return: The definitions' lines, with the section header right above each
            when the other version lacks it.
        """
        spans = tuple(source.definition_span(name=name) for name in names)
        headers = {
            header.lower: header
            for span in spans
            if (header := source.header_above(span=span)) is not None
            and source.lines[header.lower - 1] not in other_version.lines
        }
        return spans + tuple(headers[line] for line in sorted(headers))

    def arrival_changes(
        self,
        *,
        head: PythonSource,
        arriving: tuple[MovedDefinition, ...],
        context: JudgmentContext,
    ) -> ChangeKinds | None:
        """
        :param head: The head version of the module definitions move into.
        :param arriving: The definitions moving into it.
        :param context: What the judgment may consult about the pull request.
        :return: How the definitions differ from their versions in the modules they
            left, ``None`` when that is not provably mechanical.
        """
        kinds: set[ChangeKind] = set()
        for definition in arriving:
            source = context.source_left_by(definition=definition)
            old_name = definition.name_in(source_version=source)
            head_span = head.definition_span(name=definition.unqualified_names.new)
            definition_context = replace(context, review_reasons=[])
            definition_kinds = self.text_changes(
                texts=BaseAndHead(
                    base=source.lines_of(span=source.definition_span(name=old_name)),
                    head=head.lines_of(span=head_span),
                ),
                context=definition_context,
            )
            context.add_snippet_reasons(
                snippet=definition_context, lines_above=head_span.lower - 1
            )
            if definition_kinds is None:
                return None
            kinds |= definition_kinds
            if source.text != definition.source_text:
                kinds.add(MechanicalChange.RENAME)
        return frozenset(kinds)

    @staticmethod
    def imports_only_moved_names(
        *,
        remainders: BaseAndHead[PythonSource],
        moves: ModuleMoves,
        renames: RenameMap,
    ) -> bool:
        """
        :param remainders: The module's base version, the definitions leaving taken out,
            and its head version, the definitions arriving taken out.
        :param moves: The definitions moving into and out of it.
        :param renames: The renames the pull request makes throughout.
        :return: Whether each name only the head version imports is a definition that
            left it, or is bound as the module an arriving definition left binds it.
        """
        base_names = {
            binding.bound_name
            for binding in remainders.base.name_bindings(renames=renames).bindings
            if binding.source is not None
        }
        for binding in remainders.head.name_bindings_as_written.bindings:
            name = binding.bound_name
            if binding.source is None or name in base_names:
                continue
            if binding.source not in moves.allowed_sources(name=name, renames=renames):
                return False
        return True

    def rest_changes(
        self,
        *,
        remainders: BaseAndHead[PythonSource],
        change: FileVersions,
        context: JudgmentContext,
    ) -> ChangeKinds | None:
        """
        :param remainders: The module's base version, the definitions leaving taken out,
            and its head version, the definitions arriving taken out.
        :param change: The module's change.
        :param context: What the judgment may consult about the pull request.
        :return: What the change of the rest consists of, ``None`` when it is not
            provably mechanical; an added module may hold nothing else but imports
            and its docstring.
        """
        if change.texts.base is None:
            statements = remainders.head.tree.body
            documented = bool(statements) and PythonSource.is_documentation(
                statement=statements[0]
            )
            only_imports = all(
                isinstance(statement, ast.Import | ast.ImportFrom)
                for statement in statements[documented:]
            )
            if not only_imports or remainders.head.comments:
                return None
            return frozenset()
        kinds = self.source_changes(sources=remainders, context=context)
        if kinds is None or kinds != {MechanicalChange.FORMATTING}:
            return kinds
        if remainders.base.non_blank_lines == remainders.head.non_blank_lines:
            return frozenset()
        return kinds
