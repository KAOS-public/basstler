"""
What the plans of a notes branch held before.
"""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cache, cached_property

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner, GitOutputMarker
from basstler.git.commit import GitCommit
from basstler.github.repository import PullRequestReference
from basstler.locations import ProjectLocation
from basstler.plan.model import (
    ItemStatus,
    ManifestKey,
    PlanDocument,
    PlanItem,
    PlanManifest,
)
from basstler.plan.plan_check.code_names import CodeName
from basstler.plan.plan_check.written_plans import DatedText
from basstler.regular_expression import CharacterClass, RegularExpression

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

    @cached_property
    def first_mentions(self) -> dict[str, datetime]:
        """
        When the plans named each piece of code first.
        """
        mentions: dict[str, datetime] = {}
        for addition in self.additions:
            for name in CodeName.mentioned_in(text=addition.text):
                for part in name.parts:
                    mentions.setdefault(part, addition.written_at)
        return mentions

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

    def removed_item(self, *, identifier: str) -> RemovedItem | None:
        """
        :param identifier: An id the plans list no more.
        :return: The item that had it last, ``None`` where none did.
        """
        if identifier not in self.listed_identifiers:
            return None
        opening = f"{ManifestKey.IDENTIFIER.key}: {identifier}"
        removal = self.git.run(
            "log",
            GitOption.ONE_COMMIT,
            GitOption.FORMAT.join_value(value="%H"),
            GitOption.OCCURRENCES_CHANGED,
            opening,
            self.commit.object_hash,
            GitOption.END_OF_OPTIONS,
            ProjectLocation.PLANS.as_posix(),
        )
        before = f"{removal}^"
        changed = self.git.run("diff", GitOption.NAME_ONLY, before, removal).split("\n")
        manifests = (
            PlanManifest.from_yaml(text=self.git.run("show", f"{before}:{path}"))
            for path in self.git.paths_at(ProjectLocation.PLANS, commit=before)
            if path.name == PlanDocument.MANIFEST and path.as_posix() in changed
        )
        return next(
            (
                RemovedItem(manifest=manifest, item=item)
                for manifest in manifests
                for item in manifest.items
                if item.identifier == identifier
            ),
            None,
        )
