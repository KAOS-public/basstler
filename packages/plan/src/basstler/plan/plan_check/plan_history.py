"""
What the plans of a notes branch held before.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cache, cached_property

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner, GitOutputMarker
from basstler.git.commit import GitCommit
from basstler.github.repository import IssueReference, PullRequestReference
from basstler.locations import ProjectLocation
from basstler.plan.model import (
    ItemStatus,
    ManifestKey,
    PlanDocument,
    PlanItem,
    PlanManifest,
)
from basstler.plan.plan_check.written_plans import DatedText
from basstler.plan.save_subject import PlanSaveSubject
from basstler.regular_expression import Anchor, CharacterClass, RegularExpression

# %% an item the plans hold no more


@dataclass(frozen=True, kw_only=True)
class RemovedItem:
    """
    An item as the plans held it last.
    """

    manifest: PlanManifest
    """
    Its plan then.
    """

    item: PlanItem
    """
    The item.
    """

    @property
    def was_done(self) -> bool:
        """
        Whether it left the plans as finished work.
        """
        return self.item.status is ItemStatus.DONE

    @property
    def pull_request(self) -> PullRequestReference | None:
        """
        Its pull request, ``None`` where it had none.
        """
        number = self.item.pull_request_number
        if number is None:
            return None
        return PullRequestReference(
            repository=self.manifest.repository_of(item=self.item), number=number
        )


@dataclass(frozen=True, kw_only=True)
class RemovedPlan:
    """
    A plan as it was when it left the notes.
    """

    manifest: PlanManifest
    """
    What it held last.
    """

    removal_subject: str
    """
    The first line of the message of the commit that removed it.
    """

    @property
    def has_ended(self) -> bool:
        """
        Whether a save removed it, as it does when no item is left.

        A plan handed over or moved elsewhere goes on.
        """
        return ManifestKey.HANDED_OVER.key not in self.manifest.content and (
            PlanSaveSubject.is_of_save(
                subject=self.removal_subject, plan_identifier=self.manifest.identifier
            )
        )


# %% the history


@dataclass(frozen=True, kw_only=True)
class PlanHistory:
    """
    The plans of a notes branch at every commit up to one.
    """

    git: GitCommandRunner
    """
    The clone holding the commit.
    """

    commit: GitCommit
    """
    The latest commit.
    """

    @cached_property
    def additions(self) -> tuple[DatedText, ...]:
        """
        The lines each commit added to the plans, oldest first.
        """
        log = self.git.run(
            "log",
            GitOption.REVERSE,
            GitOption.PATCH,
            GitOption.NO_CONTEXT,
            GitOption.NO_COLOR,
            GitOption.NO_EXTERNAL_DIFF,
            GitOption.FORMAT.join_value(value="%x00%ct%x00"),
            self.commit.object_hash,
            GitOption.END_OF_OPTIONS,
            ProjectLocation.PLANS.as_posix(),
        )
        _, *fields = log.split(GitOutputMarker.PATH_TERMINATOR)
        return tuple(
            DatedText(
                text="\n".join(
                    line.removeprefix("+")
                    for line in patch.split("\n")
                    if line.startswith("+")
                ),
                written_at=datetime.fromtimestamp(int(seconds), tz=UTC),
            )
            for seconds, patch in itertools.batched(fields, 2, strict=True)
        )

    def first_named_at(self, *, name: str) -> datetime | None:
        """
        :param name: A name of code.
        :return: When the plans held it first, ``None`` where they only ever wrote it
            with escapes.
        """
        return next(
            (
                addition.written_at
                for addition in self.additions
                if name in addition.text
            ),
            None,
        )

    @staticmethod
    @cache
    def listed_identifier_pattern() -> re.Pattern[str]:
        """
        :return: The pattern of the line opening an item, a wave or a track.
        """
        return RegularExpression.sequence(
            f"- {ManifestKey.IDENTIFIER.key}: ",
            CharacterClass.NON_WHITESPACE.one_or_more(),
        ).compiled()

    @staticmethod
    @cache
    def recorded_branch_pattern() -> re.Pattern[str]:
        """
        :return: The pattern of the line by which an item records its branch.
        """
        return RegularExpression.sequence(
            Anchor.WORD_BOUNDARY,
            f"{ManifestKey.BRANCH.key}: ",
            CharacterClass.NON_WHITESPACE.one_or_more(),
        ).compiled()

    @property
    def recorded_branches(self) -> frozenset[str]:
        """
        Every branch an item ever recorded.
        """
        return frozenset(
            line.split(" ")[-1]
            for addition in self.additions
            for line in self.recorded_branch_pattern().findall(addition.text)
        )

    @cached_property
    def listed_identifiers(self) -> frozenset[str]:
        """
        Every id the plans ever listed.
        """
        return frozenset(
            line.split(" ")[-1]
            for addition in self.additions
            for line in self.listed_identifier_pattern().findall(addition.text)
        )

    def removed_item(
        self, *, identifier: str, plan_identifier: str | None = None
    ) -> RemovedItem | None:
        """
        :param identifier: An id the plans list no more.
        :param plan_identifier: The plan that had it, ``None`` for any.
        :return: The item that had it last, ``None`` where none did.
        """
        if identifier not in self.listed_identifiers:
            return None
        removal = self.git.run(
            "log",
            GitOption.ONE_COMMIT,
            GitOption.FORMAT.join_value(value="%H"),
            GitOption.LINES_CHANGED,
            f"{ManifestKey.IDENTIFIER.key}: {identifier}$",
            self.commit.object_hash,
            GitOption.END_OF_OPTIONS,
            (ProjectLocation.PLANS / (plan_identifier or "")).as_posix(),
        )
        if not removal:
            return None
        return next(
            (
                RemovedItem(manifest=manifest, item=item)
                for manifest in self._manifests_before(change=removal)
                if plan_identifier in {None, manifest.identifier}
                for item in manifest.items
                if item.identifier == identifier
            ),
            None,
        )

    def removed_plan(self, *, tracking_issue: IssueReference) -> RemovedPlan | None:
        """
        :param tracking_issue: An issue no plan records any more.
        :return: The plan that recorded it when its file was last deleted, ``None`` where
            none did.
        """
        removal = self.git.run(
            "log",
            GitOption.ONE_COMMIT,
            GitOption.DELETED_ONLY,
            GitOption.FORMAT.join_value(value="%H"),
            GitOption.LINES_CHANGED,
            f"^{ManifestKey.TRACKING_ISSUE.key}: {tracking_issue.number}$",
            self.commit.object_hash,
            GitOption.END_OF_OPTIONS,
            ProjectLocation.PLANS.as_posix(),
        )
        if not removal:
            return None
        subject = self.git.run(
            "log",
            GitOption.ONE_COMMIT,
            GitOption.FORMAT.join_value(value="%s"),
            removal,
        )
        return next(
            (
                RemovedPlan(manifest=manifest, removal_subject=subject)
                for manifest in self._manifests_before(
                    change=removal, listing=(GitOption.DELETED_ONLY,)
                )
                if manifest.tracking_issue == tracking_issue
            ),
            None,
        )

    def _manifests_before(
        self, *, change: str, listing: tuple[GitOption, ...] = ()
    ) -> Iterator[PlanManifest]:
        """
        :param change: A commit's hash.
        :param listing: What narrows the files listed of those it changed.
        :return: The plans whose manifests it changed, as they were before.
        """
        before = f"{change}^"
        changed = self.git.run(
            "diff", GitOption.NAME_ONLY, *listing, before, change
        ).split("\n")
        return (
            PlanManifest.from_yaml(text=self.git.run("show", f"{before}:{path}"))
            for path in self.git.paths_at(ProjectLocation.PLANS, commit=before)
            if path.name == PlanDocument.MANIFEST and path.as_posix() in changed
        )
