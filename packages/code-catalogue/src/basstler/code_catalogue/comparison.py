"""
The definitions two commits hold differently.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath
from typing import Literal

from basstler.code_catalogue.catalogue import CommitCatalogue, CommitCatalogueReader
from basstler.code_catalogue.definitions import (
    AnyDefinition,
    DefinitionKind,
    DefinitionPart,
    DefinitionRecord,
    ModuleDefinition,
)
from basstler.code_catalogue.references import Basis, DerivedReference
from basstler.git.commands import GitCommandRunner
from basstler.json_model import ValidatedJSONModel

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


# %% comparing


@dataclass(frozen=True)
class DefinitionKey:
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
        return cls(
            CommitCatalogueReader.at_revision(git, base).catalogue(),
            CommitCatalogueReader.at_revision(git, head).catalogue(),
        )

    @cached_property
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
    def related(self) -> tuple[AnyDefinition, ...]:
        """
        Every definition no change is of that holds a changed one, at any depth, or that
        a changed one refers to outside its body, a module's imports aside, in the head
        commit's order.
        """
        changed = {
            DefinitionKey.from_definition(change.head)
            for change in self.changes
            if change.head is not None
        }
        by_name: dict[tuple[str, PurePosixPath], list[AnyDefinition]] = {}
        for one in self.head.definitions:
            by_name.setdefault((one.qualified_name, one.file), []).append(one)
        wanted: set[tuple[str, PurePosixPath]] = set()
        for change in self.changes:
            references = (
                ()
                if isinstance(change.latest, ModuleDefinition)
                else change.latest.references
            )
            for reference in references:
                if isinstance(reference, DerivedReference) and reference.file:
                    wanted.add((reference.qualified_name, reference.file))
            holder = change.latest
            while holder.owner is not None:
                name = (holder.owner, holder.file)
                wanted.add(name)
                if name not in by_name:
                    break
                holder = by_name[name][0]
        return tuple(
            one
            for one in self.head.definitions
            if (one.qualified_name, one.file) in wanted
            and DefinitionKey.from_definition(one) not in changed
        )
