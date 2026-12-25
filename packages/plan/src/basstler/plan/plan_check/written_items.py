"""
The items a notes branch's plans hold, with when each text about them was written.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath

import yaml

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.github.repository import PullRequestReference, Repository
from basstler.locations import ProjectLocation
from basstler.plan.dependencies import ItemReference
from basstler.plan.item_bootstrap.manifest_text import ManifestText
from basstler.plan.model import ManifestKey, PlanDocument, PlanItem, PlanManifest

# %% one item


@dataclass(frozen=True, kw_only=True)
class DatedText:
    """
    A text and when it was last written.
    """

    text: str
    """
    The text, on one line.
    """

    written_at: datetime
    """
    When its latest line was committed. Notes whose history is cut off count as written
    at the cut, which can hide a fault and never invents one.
    """

    def sentence_around(self, *, start: int, end: int) -> str:
        """
        :param start: The position in :attr:`text` a stretch starts at.
        :param end: The position it ends at.
        :return: The sentence holding that stretch.
        """
        opening = self.text.rfind(". ", 0, start)
        closing = self.text.find(". ", end)
        return self.text[
            opening + 2 if opening >= 0 else 0 : closing + 1 if closing >= 0 else None
        ]


@dataclass(frozen=True, kw_only=True)
class WrittenItem:
    """
    A plan's item as written on the notes branch.
    """

    manifest: PlanManifest
    """
    The plan.
    """

    item: PlanItem
    """
    The item.
    """

    title: DatedText
    """
    Its title.
    """

    notes: DatedText | None
    """
    Its notes, ``None`` where it has none.
    """

    blockers: tuple[DatedText, ...]
    """
    What it says blocks it.
    """

    @property
    def reference(self) -> ItemReference:
        """
        The item, named with its plan.
        """
        return ItemReference(
            plan_id=self.manifest.identifier, item_identifier=self.item.identifier
        )

    @property
    def repository(self) -> Repository:
        """
        The repository the item's work lands in.
        """
        return self.manifest.repository_of(item=self.item)

    @property
    def texts(self) -> tuple[DatedText, ...]:
        """
        Its title, notes and blockers.
        """
        notes = () if self.notes is None else (self.notes,)
        return (self.title, *notes, *self.blockers)

    @property
    def written_at(self) -> datetime:
        """
        When its title or notes were last written.
        """
        return max(
            text.written_at for text in (self.title, self.notes) if text is not None
        )


# %% the notes branch


class BlameLine(StrEnum):
    """
    What opens the lines of ``git blame`` read here.
    """

    COMMIT_TIME = "committer-time "
    """
    The time of the commit that wrote the line below.
    """

    CONTENT = "\t"
    """
    The file's own line, which ends what is said of it.
    """


@dataclass(frozen=True, kw_only=True)
class WrittenPlans:
    """
    Every plan of a notes branch at one commit.
    """

    git: GitCommandRunner
    """
    The clone holding the commit.
    """

    commit: GitCommit
    """
    The notes branch's commit.
    """

    @cached_property
    def items(self) -> tuple[WrittenItem, ...]:
        """
        Every item of every plan, in the order of the plans' names.
        """
        return tuple(
            item
            for path in self.git.paths_at(
                ProjectLocation.PLANS, commit=self.commit.object_hash
            )
            if path.name == PlanDocument.MANIFEST
            for item in self._items_of(manifest_path=path)
        )

    def _items_of(self, *, manifest_path: PurePosixPath) -> Iterator[WrittenItem]:
        """
        :param manifest_path: A plan's manifest, from the notes branch's root.
        :return: The plan's items.
        """
        text = self.git.run("show", f"{self.commit.object_hash}:{manifest_path}")
        manifest = PlanManifest.from_yaml(text=text, path=manifest_path)
        written = ManifestText.from_text(manifest_text=text)
        if written.lists_no_items(items=written.items_node):
            return
        line_dates = self._line_dates(path=manifest_path)
        for node, item in zip(written.items_node.value, manifest.items, strict=True):
            title, notes, blockers = (
                written.value_node(mapping=node, manifest_key=key)
                for key in (
                    ManifestKey.TITLE,
                    ManifestKey.NOTES,
                    ManifestKey.BLOCKERS,
                )
            )
            yield WrittenItem(
                manifest=manifest,
                item=item,
                title=self._dated(text=title.value, node=title, line_dates=line_dates),
                notes=self._dated(text=item.notes, node=notes, line_dates=line_dates)
                if item.notes
                else None,
                blockers=tuple(
                    self._dated(text=blocker, node=entry, line_dates=line_dates)
                    for blocker, entry in zip(
                        item.blockers, blockers.value, strict=True
                    )
                )
                if item.blockers
                else (),
            )

    def pull_request_of_removed_item(
        self, *, identifier: str
    ) -> PullRequestReference | None:
        """
        :param identifier: An id some text names.
        :return: The pull request of the item with that id that the plans held last,
            ``None`` where they still hold one, never did, or it had no pull request.
        """
        if identifier in self._held_identifiers:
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
        if not removal:
            return None
        holding = self.git.attempt(
            "grep",
            GitOption.NAME_ONLY,
            GitOption.FIXED_STRINGS,
            GitOption.PATTERN,
            opening,
            f"{removal}^",
            GitOption.END_OF_OPTIONS,
            ProjectLocation.PLANS.as_posix(),
        )
        for file in holding.output.splitlines():
            if not file.endswith(PlanDocument.MANIFEST):
                continue
            manifest = PlanManifest.from_yaml(text=self.git.run("show", file))
            for item in manifest.items:
                if (
                    item.identifier == identifier
                    and item.pull_request_number is not None
                ):
                    return PullRequestReference(
                        repository=manifest.repository_of(item=item),
                        number=item.pull_request_number,
                    )
        return None

    @cached_property
    def _held_identifiers(self) -> frozenset[str]:
        """
        The id of every plan and item held.
        """
        return frozenset(
            identifier
            for item in self.items
            for identifier in (item.manifest.identifier, item.item.identifier)
        )

    def _line_dates(self, *, path: PurePosixPath) -> list[datetime]:
        """
        :param path: A file's path from the notes branch's root.
        :return: When each of its lines was committed.
        """
        blame = self.git.run(
            "blame",
            GitOption.LINE_PORCELAIN,
            self.commit.object_hash,
            GitOption.END_OF_OPTIONS,
            path.as_posix(),
        )
        return [
            datetime.fromtimestamp(
                int(line.removeprefix(BlameLine.COMMIT_TIME)), tz=UTC
            )
            for line in blame.split("\n")
            if line.startswith(BlameLine.COMMIT_TIME)
        ]

    @staticmethod
    def _dated(*, text: str, node: yaml.Node, line_dates: list[datetime]) -> DatedText:
        """
        :param text: What a value reads as.
        :param node: The value as written.
        :param line_dates: When each line of its file was committed.
        :return: The text, with when the latest of its lines was.
        """
        first, last = node.start_mark.line, node.end_mark.line
        return DatedText(
            text=" ".join(text.split()),
            written_at=max(line_dates[first : max(last, first + 1)]),
        )
