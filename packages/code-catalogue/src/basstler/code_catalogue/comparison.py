"""
The definitions two commits hold differently.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from itertools import groupby
from pathlib import PurePosixPath
from typing import Literal

from basstler.code_catalogue.catalogue import (
    CommitCatalogue,
    CommitCatalogueReader,
    PausedGarbageCollection,
)
from basstler.code_catalogue.definitions import (
    AnyDefinition,
    DefinitionKind,
    DefinitionPart,
    DefinitionRecord,
    ModuleDefinition,
)
from basstler.code_catalogue.python_source import LineSpan
from basstler.code_catalogue.references import Basis, DerivedReference
from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import ChangedLines, CommitRange
from basstler.json_model import ValidatedJSONModel
from basstler.locations import FileSuffix

# %% matching the definitions of two commits


class MatchRule(StrEnum):
    """
    Why a definition of the base commit is taken for one of the head commit.
    """

    SAME_NAME_AND_FILE = "same qualified name and file"
    """
    Both have the qualified name, occurrence and file.
    """

    SAME_NAME = "same qualified name"
    """
    Both have the qualified name and occurrence, and no other definition left does; the
    file differs.
    """


class UnmatchedReason(StrEnum):
    """
    Why a definition has no counterpart in the other commit.
    """

    NAME_IN_ONE_COMMIT = "name in one commit"
    """
    The other commit defines nothing of its qualified name; whether another name there
    replaces or precedes it is not decided.
    """

    SEVERAL_CANDIDATES = "several candidates"
    """
    Several files define its qualified name, none of them the same file in both.
    """

    UNREADABLE_FILE = "unreadable file"
    """
    The other commit's version of its file could not be read.
    """


class DefinitionMatch(ValidatedJSONModel):
    """
    How a definition was found in both commits.
    """

    rule: MatchRule
    """
    What decided it.
    """

    basis: Literal[Basis.DERIVED] = Basis.DERIVED
    """
    That both commits' sources decide it.
    """


class MissingMatch(ValidatedJSONModel):
    """
    That a definition was found in one commit only.
    """

    reason: UnmatchedReason
    """
    Why no counterpart was found.
    """

    basis: Literal[Basis.UNKNOWN] = Basis.UNKNOWN
    """
    That nothing is claimed of a counterpart under another name.
    """


# %% naming a definition


class DefinitionKey(ValidatedJSONModel):
    """
    What tells the definitions of one commit apart.
    """

    file: PurePosixPath
    """
    The file holding the definition.
    """

    qualified_name: str
    """
    Its qualified name.
    """

    occurrence: int
    """
    Which definition of that name in the file it is.
    """

    @classmethod
    def from_definition(cls, definition: AnyDefinition) -> DefinitionKey:
        """
        :param definition: A definition.
        :return: Its key.
        """
        return cls(definition.file, definition.qualified_name, definition.occurrence)

    @property
    def across_files(self) -> tuple[str, int]:
        """
        The key without its file.
        """
        return (self.qualified_name, self.occurrence)


# %% one change


class ChangeStatus(StrEnum):
    """
    What the head commit does to a definition.
    """

    ADDED = "added"
    """
    Only the head commit has a definition of its name.
    """

    REMOVED = "removed"
    """
    Only the base commit has a definition of its name.
    """

    CHANGED = "changed"
    """
    Both have it, and a part of it differs.
    """

    UNDECIDED = "undecided"
    """
    One commit has it, and the other's version of its file could not be read.
    """


class DefinitionChange(ValidatedJSONModel):
    """
    One definition the two commits hold differently.
    """

    qualified_name: str
    """
    Its qualified name.
    """

    kind: DefinitionKind
    """
    What it defines, in the head commit when that has it.
    """

    status: ChangeStatus
    """
    What the head commit does to it.
    """

    match: DefinitionMatch | MissingMatch
    """
    How it was found in both commits, or why it was not.
    """

    changed_parts: tuple[DefinitionPart, ...]
    """
    The parts that differ, none for a definition only one commit has.
    """

    base: DefinitionRecord | None
    """
    Its record in the base commit, ``None`` when that commit has none.
    """

    head: DefinitionRecord | None
    """
    Its record in the head commit, ``None`` when that commit has none.
    """

    @property
    def latest(self) -> AnyDefinition:
        """
        Its record in the head commit, or in the base commit when that has none.
        """
        return self.head or self.base

    @property
    def key(self) -> DefinitionKey:
        """
        What tells :attr:`latest` apart from the other definitions of its commit.
        """
        return DefinitionKey.from_definition(self.latest)


# %% what is around a change


class RelationKind(StrEnum):
    """
    How an unchanged definition relates to a changed one.
    """

    HOLDS = "holds"
    """
    The changed one is defined in it, at any depth.
    """

    REFERRED_TO_BY = "referred to by"
    """
    The changed one refers to it outside its body.
    """


class Relation(ValidatedJSONModel):
    """
    Why an unchanged definition is listed beside the changes.
    """

    kind: RelationKind
    """
    How it relates to the changed definition.
    """

    change: DefinitionKey
    """
    The changed definition, as its latest record names it.
    """


class RelatedDefinition(ValidatedJSONModel):
    """
    An unchanged definition of the head commit that a change is best read with.
    """

    definition: DefinitionRecord
    """
    Its record.
    """

    relations: tuple[Relation, ...]
    """
    Every reason it is listed, in the order of the changes.
    """


# %% what no changed definition covers


class UncoveredReason(StrEnum):
    """
    Why lines the commits hold differently are in no changed definition.
    """

    NOT_PYTHON = "not Python"
    """
    The file is no Python file, so nothing in it is a definition.
    """

    UNREADABLE_FILE = "unreadable file"
    """
    That commit's version of the file could not be read.
    """

    ONLY_IN_MODULE = "only in a changed module"
    """
    The lines are in no changed definition but the module itself, as those of an import
    or a statement of its top level are.
    """

    IN_NO_CHANGED_DEFINITION = "in no changed definition"
    """
    What the catalogue records of the file is the same there, as it is for formatting,
    comments and blank lines.
    """


class UncoveredLines(ValidatedJSONModel):
    """
    Lines of one file the commits hold differently, outside every changed definition.
    """

    file: PurePosixPath
    """
    The file, from the commits' root; a moved one is listed at both its paths.
    """

    reason: UncoveredReason
    """
    Why no changed definition covers them.
    """

    base: tuple[LineSpan, ...]
    """
    The lines the head commit no longer has.
    """

    head: tuple[LineSpan, ...]
    """
    The lines the base commit does not have; without lines in either, git compares the
    file as binary or only its mode changes.
    """


# %% comparing


@dataclass(frozen=True)
class CatalogueComparison:
    """
    What a head commit changes of the definitions of a base commit.
    """

    base: CommitCatalogue
    """
    The base commit's catalogue.
    """

    head: CommitCatalogue
    """
    The head commit's catalogue.
    """

    changed_lines: tuple[ChangedLines, ...]
    """
    The lines of every file the commits hold differently.
    """

    @classmethod
    def between(
        cls, git: GitCommandRunner, base: str, head: str
    ) -> CatalogueComparison:
        """
        :param git: The checkout holding both commits.
        :param base: The commit the change starts from, by any name git resolves.
        :param head: The commit it ends at.
        :return: Their comparison.
        """
        base_reader = CommitCatalogueReader.at_revision(git, base)
        head_reader = CommitCatalogueReader.at_revision(git, head, base_reader)
        return cls(
            base_reader.catalogue(),
            head_reader.catalogue(),
            CommitRange(
                git, base_reader.tree.commit, head_reader.tree.commit
            ).changed_lines(),
        )

    @cached_property
    @PausedGarbageCollection()
    def changes(self) -> tuple[DefinitionChange, ...]:
        """
        Every definition the commits hold differently, ordered by file, then as written.
        """
        base = {
            DefinitionKey.from_definition(one): one for one in self.base.definitions
        }
        head = {
            DefinitionKey.from_definition(one): one for one in self.head.definitions
        }
        found = [
            *self.changes_of_pairs(
                [(base[key], head[key]) for key in base if key in head],
                MatchRule.SAME_NAME_AND_FILE,
            ),
            *self.changes_across_files(
                {key: one for key, one in base.items() if key not in head},
                {key: one for key, one in head.items() if key not in base},
            ),
        ]
        return tuple(
            sorted(
                found,
                key=lambda change: (
                    change.latest.file,
                    change.latest.lines.first,
                    change.qualified_name,
                    change.latest.occurrence,
                    change.status,
                ),
            )
        )

    def changes_across_files(
        self,
        removed: dict[DefinitionKey, AnyDefinition],
        added: dict[DefinitionKey, AnyDefinition],
    ) -> Iterator[DefinitionChange]:
        """
        :param removed: The definitions the head commit has not in the same file.
        :param added: The definitions the base commit has not in the same file.
        :return: The change of each, one whose name exactly one of the others has
            matched to it.
        """
        removed_names = Counter(key.across_files for key in removed)
        added_names = Counter(key.across_files for key in added)
        moved = {
            name
            for name, count in removed_names.items()
            if count == 1 and added_names[name] == 1
        }
        targets = {
            key.across_files: one
            for key, one in added.items()
            if key.across_files in moved
        }
        yield from self.changes_of_pairs(
            [
                (one, targets[key.across_files])
                for key, one in removed.items()
                if key.across_files in moved
            ],
            MatchRule.SAME_NAME,
        )
        for key, one in removed.items():
            if key.across_files not in moved:
                yield self.unmatched_change(
                    one,
                    ChangeStatus.REMOVED,
                    self.head,
                    key.across_files in added_names,
                )
        for key, one in added.items():
            if key.across_files not in moved:
                yield self.unmatched_change(
                    one,
                    ChangeStatus.ADDED,
                    self.base,
                    key.across_files in removed_names,
                )

    @staticmethod
    def changes_of_pairs(
        pairs: list[tuple[AnyDefinition, AnyDefinition]], rule: MatchRule
    ) -> Iterator[DefinitionChange]:
        """
        :param pairs: Definitions found in both commits, the base's first.
        :param rule: What matched them.
        :return: The change of each pair that differs.
        """
        for base, head in pairs:
            changed = CatalogueComparison.changed_parts(base, head)
            if changed:
                yield DefinitionChange(
                    head.qualified_name,
                    head.kind,
                    ChangeStatus.CHANGED,
                    DefinitionMatch(rule),
                    changed,
                    base,
                    head,
                )

    @staticmethod
    def changed_parts(
        base: AnyDefinition, head: AnyDefinition
    ) -> tuple[DefinitionPart, ...]:
        """
        :param base: A definition in the base commit.
        :param head: The same definition in the head commit.
        :return: The parts they hold differently, in the order the parts are declared.
        """
        base_parts, head_parts = base.parts, head.parts
        base_names, head_names = (one.referenced_definitions for one in (base, head))
        changed = {
            part
            for part in base_parts.keys() | head_parts.keys()
            if base_parts.get(part) != head_parts.get(part)
        }
        if base.file != head.file:
            changed.add(DefinitionPart.FILE)
        if any(
            base_names[text] != head_names[text]
            for text in base_names.keys() & head_names.keys()
        ):
            changed.add(DefinitionPart.REFERENCED_DEFINITIONS)
        return tuple(part for part in DefinitionPart if part in changed)

    @staticmethod
    def unmatched_change(
        definition: AnyDefinition,
        status: ChangeStatus,
        other: CommitCatalogue,
        has_candidates: bool,
    ) -> DefinitionChange:
        """
        :param definition: A definition only one commit has.
        :param status: Whether the head commit adds or removes it.
        :param other: The catalogue of the commit without it.
        :param has_candidates: Whether that commit defines its name in other files.
        :return: Its change, undecided when the other commit's version of its file could
            not be read.
        """
        is_unreadable = definition.file in {
            unreadable.file for unreadable in other.unreadable_files
        }
        if is_unreadable:
            reason = UnmatchedReason.UNREADABLE_FILE
        elif has_candidates:
            reason = UnmatchedReason.SEVERAL_CANDIDATES
        else:
            reason = UnmatchedReason.NAME_IN_ONE_COMMIT
        return DefinitionChange(
            definition.qualified_name,
            definition.kind,
            ChangeStatus.UNDECIDED if is_unreadable else status,
            MissingMatch(reason),
            (),
            definition if status is ChangeStatus.REMOVED else None,
            definition if status is ChangeStatus.ADDED else None,
        )

    @cached_property
    def related(self) -> tuple[RelatedDefinition, ...]:
        """
        Every unchanged definition of the head commit that holds a changed one, or that
        a changed one refers to outside its body, a module's imports aside, in the head
        commit's order.
        """
        by_name: dict[tuple[str, PurePosixPath], list[AnyDefinition]] = {}
        for one in self.head.definitions:
            by_name.setdefault((one.qualified_name, one.file), []).append(one)
        relations: dict[DefinitionKey, dict[Relation, None]] = {}
        for change in self.changes:
            for kind, name in self.names_around(change.latest, by_name):
                for one in by_name.get(name, []):
                    relations.setdefault(DefinitionKey.from_definition(one), {})[
                        Relation(kind, change.key)
                    ] = None
        for change in self.changes:
            if change.head is not None:
                relations.pop(DefinitionKey.from_definition(change.head), None)
        keys = {
            DefinitionKey.from_definition(one): one for one in self.head.definitions
        }
        return tuple(
            RelatedDefinition(one, tuple(relations[key]))
            for key, one in keys.items()
            if key in relations
        )

    @staticmethod
    def names_around(
        definition: AnyDefinition,
        by_name: Mapping[tuple[str, PurePosixPath], list[AnyDefinition]],
    ) -> Iterator[tuple[RelationKind, tuple[str, PurePosixPath]]]:
        """
        :param definition: A changed definition.
        :param by_name: The head commit's definitions, by qualified name and file.
        :return: The name and file of each definition holding it or referred to by it,
            with how that one relates to it.
        """
        holder = definition
        while holder.owner is not None:
            name = (holder.owner, holder.file)
            yield RelationKind.HOLDS, name
            if name not in by_name:
                break
            holder = by_name[name][0]
        if isinstance(definition, ModuleDefinition):
            return
        for reference in definition.references:
            if isinstance(reference, DerivedReference) and reference.file:
                yield (
                    RelationKind.REFERRED_TO_BY,
                    (reference.qualified_name, reference.file),
                )

    # %%% the lines left out

    @cached_property
    def uncovered(self) -> tuple[UncoveredLines, ...]:
        """
        Every line the commits hold differently that is in no changed definition other
        than a module, ordered by file, then by reason.
        """
        base = CoveredLines.from_records(
            self.base, [change.base for change in self.changes if change.base]
        )
        head = CoveredLines.from_records(
            self.head, [change.head for change in self.changes if change.head]
        )
        listed: list[UncoveredLines] = []
        for changed in self.changed_lines:
            base_reason, base_lines = base.left_out(changed.path, changed.base)
            head_reason, head_lines = head.left_out(changed.path, changed.head)
            for reason in UncoveredReason:
                spans = (
                    base_lines if reason is base_reason else (),
                    head_lines if reason is head_reason else (),
                )
                is_without_lines = not (changed.base or changed.head)
                if any(spans) or (is_without_lines and reason is head_reason):
                    listed.append(UncoveredLines(changed.path, reason, *spans))
        return tuple(listed)


@dataclass(frozen=True)
class CoveredLines:
    """
    The lines of one commit its changed definitions are written on.
    """

    lines: Mapping[PurePosixPath, frozenset[int]]
    """
    The number of each line of a changed definition other than a module, by file.
    """

    changed_modules: frozenset[PurePosixPath]
    """
    The files whose module is itself a changed definition.
    """

    unreadable_files: frozenset[PurePosixPath]
    """
    The files whose definitions are unknown.
    """

    @classmethod
    def from_records(
        cls, catalogue: CommitCatalogue, changed: list[AnyDefinition]
    ) -> CoveredLines:
        """
        :param catalogue: A commit's catalogue.
        :param changed: The commit's records of the changed definitions.
        :return: The lines they are written on.
        """
        lines: dict[PurePosixPath, set[int]] = {}
        for one in changed:
            if not isinstance(one, ModuleDefinition):
                lines.setdefault(one.file, set()).update(one.lines.numbers)
        return cls(
            {file: frozenset(numbers) for file, numbers in lines.items()},
            frozenset(one.file for one in changed if isinstance(one, ModuleDefinition)),
            frozenset(unreadable.file for unreadable in catalogue.unreadable_files),
        )

    def left_out(
        self, file: PurePosixPath, runs: tuple[range, ...]
    ) -> tuple[UncoveredReason, tuple[LineSpan, ...]]:
        """
        :param file: A changed file.
        :param runs: The runs of its lines the other commit does not have.
        :return: The lines among them no changed definition is written on, and why.
        """
        covered = self.lines.get(file, frozenset())
        numbers = [number for run in runs for number in run if number not in covered]
        return self.reason_for(file), tuple(self.spans_of(numbers))

    def reason_for(self, file: PurePosixPath) -> UncoveredReason:
        """
        :param file: A changed file.
        :return: Why a line of it may be in no changed definition.
        """
        if file.suffix != FileSuffix.PYTHON:
            return UncoveredReason.NOT_PYTHON
        if file in self.unreadable_files:
            return UncoveredReason.UNREADABLE_FILE
        if file in self.changed_modules:
            return UncoveredReason.ONLY_IN_MODULE
        return UncoveredReason.IN_NO_CHANGED_DEFINITION

    @staticmethod
    def spans_of(numbers: list[int]) -> Iterator[LineSpan]:
        """
        :param numbers: Line numbers, in order.
        :return: The runs they form.
        """
        for _, run in groupby(enumerate(numbers), lambda place: place[1] - place[0]):
            lines = [number for _, number in run]
            yield LineSpan(lines[0], lines[-1])
