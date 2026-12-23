"""
Finding the definitions a pull request moves from one module to another, as renames of
their dotted paths, and judging the modules they move between.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from basstler.class_property import classproperty
from basstler.review_triage.commit_tree import CommitModules
from basstler.review_triage.comparison import FileVersions
from basstler.review_triage.moved_definitions import MovedDefinition, MovedDefinitions
from basstler.github.pull_request_changes import PullRequestChanges
from basstler.review_triage.python_source import PythonSource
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
        head_names = PythonSource(text=change.head_text).defined_names
        if change.base_text is None:
            return head_names
        return head_names - PythonSource(text=change.base_text).defined_names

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
            PythonSource(text=change.base_text).defined_names
            - PythonSource(text=change.head_text).defined_names
        )
        for name in sorted(removed):
            yield module, name
