"""
Finding the definitions a pull request moves from one module to another, as renames of
their dotted paths, and judging the modules they move between.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass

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
from basstler.review_triage.keyword_arguments import KeywordArgumentComparison
from basstler.review_triage.moved_definitions import MovedDefinition, MovedDefinitions
from basstler.github.pull_request_changes import PullRequestChanges
from basstler.review_triage.python_source import LineSpan, PythonSource
from basstler.review_triage.rename_sources import RenameSource
from basstler.review_triage.renames import (
    DOTTED_NAME_SEPARATOR,
    DottedPath,
    Rename,
    RenameDecisions,
    RenameMap,
)
from basstler.locations import FileSuffix

# %% detection


@dataclass(frozen=True, kw_only=True)
class DefinitionMoveDetection(RenameSource):
    """
    Detects a top-level definition that leaves a module the head commit keeps and is
    added to exactly one other module, as a rename of its dotted path.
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
        renames = [
            Rename(
                old=f"{old_module}.{name}",
                new=f"{new_modules[0]}.{name}",
                found_by=self,
            )
            for change in modules
            for old_module, name in self.removed_names(change=change, base=base)
            if len(new_modules := gained.get(name, [])) == 1
            and DOTTED_NAME_SEPARATOR in old_module
        ]
        return RenameDecisions(
            accepted=tuple(sorted(renames, key=lambda rename: rename.old))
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
            old_module, _, name = rename.old.rpartition(DOTTED_NAME_SEPARATOR)
            source = next(
                (
                    candidate
                    for candidate in sources.get(old_module, [])
                    if name
                    in PythonSource.from_text(text=candidate.base_text).defined_names
                ),
                None,
            )
            target = next(
                (
                    candidate
                    for candidate in targets.get(
                        rename.new.rpartition(DOTTED_NAME_SEPARATOR)[0], []
                    )
                    if name
                    in PythonSource.from_text(text=candidate.head_text).defined_names
                ),
                None,
            )
            if (
                not isinstance(rename.found_by, DefinitionMoveDetection)
                or source is None
                or target is None
            ):
                continue
            moved.append(
                MovedDefinition(
                    name=name,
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
    def removed_names(
        *, change: FileVersions, base: CommitModules
    ) -> Iterator[tuple[str, str]]:
        """
        :param change: A changed module.
        :param base: The base commit.
        :return: The module's dotted path in the base commit with each name its base
            version defines and its head version no longer does.
        """
        if change.base_text is None or change.head_text is None:
            return
        module = base.module_path(path=change.previous_path or change.path)
        removed = (
            PythonSource.from_text(text=change.base_text).defined_names
            - PythonSource.from_text(text=change.head_text).defined_names
        )
        for name in sorted(removed):
            yield module, name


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
        head_rest = head.without(
            spans=self.spans(source=head, definitions=arriving, other_version=base)
        )
        base_rest = base.without(
            spans=self.spans(source=base, definitions=leaving, other_version=head)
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
        *,
        source: PythonSource,
        definitions: tuple[MovedDefinition, ...],
        other_version: PythonSource,
    ) -> tuple[LineSpan, ...]:
        """
        :param source: One version of a module.
        :param definitions: Definitions it holds that the other version does not.
        :param other_version: The module's other version.
        :return: The definitions' lines, with the section header right above each
            when the other version lacks it.
        """
        spans = tuple(
            source.definition_span(name=definition.name) for definition in definitions
        )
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
            source = definition.source
            definition_kinds = self.text_changes(
                base_text=source.lines_of(
                    span=source.definition_span(name=definition.name)
                ),
                head_text=head.lines_of(
                    span=head.definition_span(name=definition.name)
                ),
                context=context,
            )
            if definition_kinds is None:
                return None
            kinds |= definition_kinds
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
                if definition.name == name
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
