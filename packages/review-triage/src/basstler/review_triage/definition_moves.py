"""
Finding the definitions a pull request moves from one module to another, as renames of
their dotted paths, and judging the modules they move between.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass, replace

from basstler.class_property import classproperty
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
        base = CommitModules(tree=changes.commits.base_tree)
        head = CommitModules(tree=changes.commits.head_tree)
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
        succession = DefinitionSuccession.from_changes(changes=changes)
        renames: list[Rename] = [
            *self.moves_keeping_name(
                removed=removed, gained=gained, succession=succession
            ),
            *self.moves_giving_new_name(
                removed=removed,
                candidates=RenameDetection.candidates(changes=changes),
                gained=gained,
                succession=succession,
            ),
        ]
        return RenameDecisions(
            accepted=tuple(sorted(renames, key=lambda rename: rename.old))
        )

    def moves_keeping_name(
        self,
        *,
        removed: list[ModuleMember],
        gained: dict[str, list[str]],
        succession: DefinitionSuccession,
    ) -> Iterator[Rename]:
        """
        :param removed: The definitions that left a module the head commit keeps.
        :param gained: The modules newly defining each name.
        :param succession: Which added definition carries on each removed one.
        :return: The moves of a definition to the one module newly defining its name,
            where the code of neither pairs it with another definition.
        """
        for definition in removed:
            new_modules = gained.get(definition.member_name, [])
            if len(new_modules) != 1:
                continue
            moved = replace(definition, module=new_modules[0])
            if succession.is_uncontested(removed=definition, added=moved):
                yield Rename(
                    old=definition.dotted_path, new=moved.dotted_path, found_by=self
                )

    def moves_giving_new_name(
        self,
        *,
        removed: list[ModuleMember],
        candidates: RenameCandidates,
        gained: dict[str, list[str]],
        succession: DefinitionSuccession,
    ) -> Iterator[MemberRename]:
        """
        :param removed: The definitions that left a module the head commit keeps.
        :param candidates: Every substitution the pull request's diff makes.
        :param gained: The modules newly defining each name.
        :param succession: Which added definition carries on each removed one.
        :return: The moves of a definition to another module under a new name, where
            its successor's code and the diff's substitutions both say so.
        """
        new_names = candidates.dominant_pairs(
            olds=frozenset(definition.member_name for definition in removed),
            news=frozenset(gained),
        )
        for definition in removed:
            successor = succession.successors.get(definition)
            if (
                successor is not None
                and successor.module != definition.module
                and successor.member_name == new_names.get(definition.member_name)
            ):
                yield MemberRename(
                    old=definition.dotted_path, new=successor.dotted_path, found_by=self
                )

    def moved_definitions(
        self, *, changes: PullRequestChanges, renames: RenameMap
    ) -> MovedDefinitions:
        """
        :param changes: A pull request and the files it changes.
        :param renames: The renames applied in judging its files.
        :return: The definitions those renames move between modules it changes.
        """
        base = CommitModules(tree=changes.commits.base_tree)
        head = CommitModules(tree=changes.commits.head_tree)
        modules = [
            change
            for change in changes.files
            if change.path.suffix == FileSuffix.PYTHON
            and change.head_text is not None
            and PythonSource.every_version_parses(change=change)
        ]
        sources: dict[str, list[FileVersions]] = {}
        targets: dict[str, list[FileVersions]] = {}
        for change in modules:
            if change.base_text is not None:
                module = base.module_path(path=change.previous_path or change.path)
                sources.setdefault(module, []).append(change)
            targets.setdefault(head.module_path(path=change.path), []).append(change)
        moved = []
        for rename in renames.renames:
            if not isinstance(rename.found_by, DefinitionMoveDetection):
                continue
            old = ModuleMember.from_dotted_path(dotted_path=rename.old)
            new = ModuleMember.from_dotted_path(dotted_path=rename.new)
            source = next(
                (
                    candidate
                    for candidate in sources.get(old.module, [])
                    if old.member_name
                    in PythonSource.from_text(text=candidate.base_text).defined_names
                ),
                None,
            )
            target = next(
                (
                    candidate
                    for candidate in targets.get(new.module, [])
                    if new.member_name
                    in PythonSource.from_text(text=candidate.head_text).defined_names
                ),
                None,
            )
            if source is None or target is None:
                continue
            moved.append(
                MovedDefinition(
                    source_path=source.previous_path or source.path,
                    source_text=source.base_text,
                    source_package=base.package(
                        path=source.previous_path or source.path
                    ),
                    target_path=target.path,
                    old_path=DottedPath.parse(text=rename.old),
                    new_path=DottedPath.parse(text=rename.new),
                )
            )
        return MovedDefinitions(definitions=tuple(moved))

    @staticmethod
    def added_names(*, change: FileVersions) -> frozenset[str]:
        """
        :param change: A changed module.
        :return: The names its head version defines and its base version did not.
        """
        if change.head_text is None:
            return frozenset()
        head_names = PythonSource.from_text(text=change.head_text).defined_names
        if change.base_text is None:
            return head_names
        return head_names - PythonSource.from_text(text=change.base_text).defined_names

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
        if change.base_text is None or change.head_text is None:
            return
        module = base.module_path(path=change.previous_path or change.path)
        removed = (
            PythonSource.from_text(text=change.base_text).defined_names
            - PythonSource.from_text(text=change.head_text).defined_names
        )
        for name in sorted(removed):
            yield ModuleMember(module=module, member_name=name)


# %% judging the modules definitions move between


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
            change.base_text is None
            and change.head_text is not None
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
        base_path = change.previous_path or change.path
        arriving = context.moved_definitions.arriving_at(path=change.path)
        leaving = context.moved_definitions.leaving(path=base_path)
        if not arriving and not leaving:
            if change.base_text is None:
                return None
            return super().changes(change=change, context=context)
        head = PythonSource.from_text(
            text=change.head_text,
            package=context.package_of(modules=context.head_modules, path=change.path),
        )
        base = PythonSource.from_text(
            text=change.base_text or "",
            package=context.package_of(modules=context.base_modules, path=base_path),
        )
        head_rest = head.empty_lines(
            spans=self.spans(
                source=head,
                names=[definition.new_name for definition in arriving],
                other_version=base,
            )
        )
        base_rest = base.empty_lines(
            spans=self.spans(
                source=base,
                names=[
                    definition.name_in(source_version=base) for definition in leaving
                ],
                other_version=head,
            )
        )
        arrival_kinds = self.arrival_changes(
            head=head, arriving=arriving, context=context
        )
        if arrival_kinds is None or not self.imports_only_moved_names(
            base_rest=base_rest,
            head_rest=head_rest,
            arriving=arriving,
            leaving=leaving,
            renames=context.renames,
        ):
            return None
        rest_kinds = self.rest_changes(
            base_rest=base_rest, head_rest=head_rest, change=change, context=context
        )
        if rest_kinds is None:
            return None
        kinds = set(arrival_kinds | rest_kinds)
        if arriving:
            kinds.add(MechanicalChange.DEFINITIONS_MOVED_IN)
        if leaving:
            kinds.add(MechanicalChange.DEFINITIONS_MOVED_OUT)
        return frozenset(kinds)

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
            head_span = head.definition_span(name=definition.new_name)
            definition_context = replace(context, review_reasons=[])
            definition_kinds = self.text_changes(
                base_text=source.lines_of(span=source.definition_span(name=old_name)),
                head_text=head.lines_of(span=head_span),
                context=definition_context,
            )
            context.review_reasons.extend(
                replace(reason, line=reason.line + head_span.lower - 1)
                for reason in definition_context.review_reasons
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
        base_rest: PythonSource,
        head_rest: PythonSource,
        arriving: tuple[MovedDefinition, ...],
        leaving: tuple[MovedDefinition, ...],
        renames: RenameMap,
    ) -> bool:
        """
        :param base_rest: The module's base version, the definitions leaving taken out.
        :param head_rest: Its head version, the definitions arriving taken out.
        :param arriving: The definitions moving into it.
        :param leaving: The definitions moving out of it.
        :param renames: The renames the pull request makes throughout.
        :return: Whether each name only the head version imports is a definition that
            left it, or is bound as the module an arriving definition left binds it.
        """
        base_names = {
            binding.bound_name
            for binding in base_rest.name_bindings(renames=renames).bindings
            if binding.source is not None
        }
        for binding in head_rest.name_bindings_as_written.bindings:
            name = binding.bound_name
            if binding.source is None or name in base_names:
                continue
            allowed = {
                definition.new_path.text
                for definition in leaving
                if definition.new_name == name
            }
            for definition in arriving:
                source = definition.source
                allowed |= source.name_bindings(renames=renames).sources_of(
                    bound_name=name
                )
                if name in source.defined_names:
                    allowed.add(
                        renames.renamed_identifier(
                            identifier=definition.old_path.parent.member(name=name).text
                        )
                    )
            if binding.source not in allowed:
                return False
        return True

    def rest_changes(
        self,
        *,
        base_rest: PythonSource,
        head_rest: PythonSource,
        change: FileVersions,
        context: JudgmentContext,
    ) -> ChangeKinds | None:
        """
        :param base_rest: The module's base version, the definitions leaving taken out.
        :param head_rest: Its head version, the definitions arriving taken out.
        :param change: The module's change.
        :param context: What the judgment may consult about the pull request.
        :return: What the change of the rest consists of, ``None`` when it is not
            provably mechanical; an added module may hold nothing else but imports
            and its docstring.
        """
        if change.base_text is None:
            statements = head_rest.tree.body
            documented = bool(statements) and PythonSource.is_documentation(
                statement=statements[0]
            )
            only_imports = all(
                isinstance(statement, ast.Import | ast.ImportFrom)
                for statement in statements[documented:]
            )
            if not only_imports or head_rest.comments:
                return None
            return frozenset()
        kinds = self.source_changes(base=base_rest, head=head_rest, context=context)
        if kinds is None or kinds != {MechanicalChange.FORMATTING}:
            return kinds
        if base_rest.non_blank_lines == head_rest.non_blank_lines:
            return frozenset()
        return kinds
