"""
The plans a notes branch holds, with when each of their texts was written.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum
from functools import cache, cached_property
from pathlib import PurePosixPath
from typing import Any

import yaml

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.github.repository import Repository
from basstler.locations import ProjectLocation
from basstler.plan.dependencies import ItemReference
from basstler.plan.exceptions import (
    InvalidManifestRoot,
    InvalidWaitsFor,
    UnknownManifestValue,
    UnknownStatus,
)
from basstler.plan.item_bootstrap.manifest_text import ManifestText
from basstler.plan.model import (
    DueDay,
    ItemStatus,
    ManifestKey,
    PlanDocument,
    PlanItem,
    PlanManifest,
)
from basstler.plan.size_limits import RoadmapLine, RoadmapMarker
from basstler.plan.validation import PlanValidator
from basstler.regular_expression import Anchor, RegularExpression
from basstler.text_file import NamedTextStream

# %% one text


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
    When its latest line was committed.
    """

    is_blocker: bool = False
    """
    Whether it is what an item says blocks it, so all it names holds the item.
    """

    @staticmethod
    @cache
    def sentence_end_pattern() -> re.Pattern[str]:
        """
        >>> pattern = DatedText.sentence_end_pattern()
        >>> pattern.split("It is PR no. #7. Then wait.")
        ['It is PR no. #7', 'Then wait.']

        :return: The pattern of the full stop and the space between two sentences, which
            is not the one in *no. #7*.
        """
        end = ". "
        abbreviation = RegularExpression.sequence(Anchor.WORD_BOUNDARY, "no")
        return (
            RegularExpression.either(
                RegularExpression.sequence(
                    RegularExpression.negative_lookbehind(piece=abbreviation), end
                ),
                RegularExpression.sequence(
                    end, RegularExpression.negative_lookahead(piece="#")
                ),
            )
            .case_insensitive()
            .compiled()
        )

    @property
    def sentences(self) -> tuple[str, ...]:
        """
        Its sentences, without what separates them.
        """
        *others, last = self.sentence_end_pattern().split(self.text)
        return (*(f"{sentence}." for sentence in others), last)

    def sentence_around(self, *, start: int, end: int) -> str:
        """
        :param start: The position in :attr:`text` a stretch starts at.
        :param end: The position it ends at.
        :return: The sentence holding that stretch.
        """
        ends = tuple(self.sentence_end_pattern().finditer(self.text))
        opening = max((each.end() for each in ends if each.end() <= start), default=0)
        closing = min(
            (each.start() + 1 for each in ends if each.start() >= end), default=None
        )
        return self.text[opening:closing]


# %% the parts of a plan


@dataclass(frozen=True, kw_only=True)
class WrittenPart(ABC):
    """
    A part of a plan with texts of its own.
    """

    manifest: PlanManifest
    """
    The plan.
    """

    @property
    @abstractmethod
    def reference_text(self) -> str:
        """
        What names the part among all plans.
        """

    @property
    @abstractmethod
    def texts(self) -> tuple[DatedText, ...]:
        """
        What is written about it.
        """

    @property
    @abstractmethod
    def due_day(self) -> DueDay | None:
        """
        When it has to be done, ``None`` where its fields do not say.
        """

    @property
    @abstractmethod
    def repository(self) -> Repository:
        """
        The repository its work lands in.
        """

    @property
    @abstractmethod
    def items(self) -> tuple[PlanItem, ...]:
        """
        The items the texts speak of.
        """

    @property
    def branch_name(self) -> str | None:
        """
        The branch its work is on, ``None`` where it has none.
        """
        return None

    @property
    def is_begun(self) -> bool:
        """
        Whether someone started one of :attr:`items`.
        """
        return any(item.status is not ItemStatus.NOT_STARTED for item in self.items)

    @property
    def open_items(self) -> tuple[PlanItem, ...]:
        """
        Those of :attr:`items` someone is still going to do.
        """
        return tuple(
            item
            for item in self.items
            if item.status not in {ItemStatus.DONE, ItemStatus.DEFERRED}
        )


@dataclass(frozen=True, kw_only=True)
class WrittenItem(WrittenPart):
    """
    A plan's item as written on the notes branch.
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
        What names the item among all plans.
        """
        return ItemReference(
            plan_id=self.manifest.identifier, item_identifier=self.item.identifier
        )

    @property
    def reference_text(self) -> str:
        return self.reference.text

    @property
    def due_day(self) -> DueDay | None:
        return DueDay.from_content(content=self.item.content)

    @property
    def repository(self) -> Repository:
        return self.manifest.repository_of(item=self.item)

    @property
    def texts(self) -> tuple[DatedText, ...]:
        notes = () if self.notes is None else (self.notes,)
        return (self.title, *notes, *self.blockers)

    @property
    def items(self) -> tuple[PlanItem, ...]:
        return (self.item,)

    @property
    def branch_name(self) -> str | None:
        """
        :attr:`WrittenPart.branch_name`, as the item records it.
        """
        return self.item.content.get(ManifestKey.BRANCH.key)

    @property
    def written_at(self) -> datetime:
        """
        When its title or notes were last written.
        """
        return max(
            text.written_at for text in (self.title, self.notes) if text is not None
        )


class PlanSection(StrEnum):
    """
    The parts of a plan beside its items.
    """

    DESCRIPTION = "description"
    """
    What the plan is for.
    """

    WAVE = "wave"
    """
    A stage of the plan.
    """

    TRACK = "track"
    """
    A line of work within a wave.
    """

    ROADMAP = "roadmap"
    """
    One entry of the rules every item follows.
    """


@dataclass(frozen=True, kw_only=True)
class WrittenSection(WrittenPart):
    """
    A text of a plan about several of its items.
    """

    section: PlanSection
    """
    Which part of the plan it is.
    """

    dated_texts: tuple[DatedText, ...]
    """
    What is written there.
    """

    described_items: tuple[PlanItem, ...]
    """
    The items it is about.
    """

    identifier: str | None = None
    """
    The wave's or track's id, ``None`` for another part.
    """

    due_day: DueDay | None = None
    """
    :attr:`WrittenPart.due_day`, which a roadmap entry never has.
    """

    @property
    def reference_text(self) -> str:
        names = (self.manifest.identifier, self.section, self.identifier)
        return " ".join(name for name in names if name is not None)

    @property
    def repository(self) -> Repository:
        return self.manifest.default_repository

    @property
    def texts(self) -> tuple[DatedText, ...]:
        return self.dated_texts

    @property
    def items(self) -> tuple[PlanItem, ...]:
        return self.described_items


# %% one plan


@dataclass(frozen=True, kw_only=True)
class WrittenPlan:
    """
    One plan of the notes branch, in its parts.
    """

    manifest: PlanManifest
    """
    What it holds.
    """

    items: tuple[WrittenItem, ...]
    """
    Its items.
    """

    sections: tuple[WrittenSection, ...]
    """
    Its other parts.
    """

    @property
    def has_open_items(self) -> bool:
        """
        Whether someone is still going to do any of it.
        """
        return any(item.open_items for item in self.items)


@dataclass(frozen=True, kw_only=True)
class DatedManifest:
    """
    A plan's manifest as text, with when each line was written.
    """

    manifest: PlanManifest
    """
    What it holds.
    """

    written: ManifestText
    """
    Its text.
    """

    line_dates: tuple[datetime, ...]
    """
    When each of its lines was committed.
    """

    def dated(self, *, text: str, node: yaml.Node) -> DatedText:
        """
        :param text: What a value reads as.
        :param node: The value as written.
        :return: The text, with when the latest of its lines was.
        """
        first, last = node.start_mark.line, node.end_mark.line
        return DatedText(
            text=" ".join(text.split()),
            written_at=max(self.line_dates[first : max(last, first + 1)]),
        )

    def dated_values(
        self, *, mapping: yaml.Node, keys: tuple[ManifestKey, ...]
    ) -> tuple[DatedText, ...]:
        """
        :param mapping: A mapping of the manifest.
        :param keys: The keys to read.
        :return: The text of each it has.
        """
        nodes = (
            self.written.value_node(mapping=mapping, manifest_key=key) for key in keys
        )
        return tuple(
            self.dated(text=node.value, node=node)
            for node in nodes
            if node is not None and node.value
        )

    @property
    def items(self) -> tuple[WrittenItem, ...]:
        """
        The plan's items.
        """
        if self.written.lists_no_items(items=self.written.items_node):
            return ()
        return tuple(
            self._item(node=node, item=item)
            for node, item in zip(
                self.written.items_node.value, self.manifest.items, strict=True
            )
        )

    def _item(self, *, node: yaml.Node, item: PlanItem) -> WrittenItem:
        """
        :param node: An item as written.
        :param item: The item.
        :return: Both together.
        """
        blockers = self.written.value_node(
            mapping=node, manifest_key=ManifestKey.BLOCKERS
        )
        return WrittenItem(
            manifest=self.manifest,
            item=item,
            title=self.dated_values(mapping=node, keys=(ManifestKey.TITLE,))[0],
            notes=next(
                iter(self.dated_values(mapping=node, keys=(ManifestKey.NOTES,))), None
            ),
            blockers=tuple(
                replace(self.dated(text=blocker, node=entry), is_blocker=True)
                for blocker, entry in zip(item.blockers, blockers.value, strict=True)
            )
            if item.blockers
            else (),
        )

    @property
    def sections(self) -> Iterator[WrittenSection]:
        """
        The plan's description, waves and tracks that say anything.
        """
        root = yaml.compose(self.written.text, Loader=yaml.SafeLoader)
        yield from self._section(
            section=PlanSection.DESCRIPTION,
            mapping=root,
            content=self.manifest.content,
            keys=(ManifestKey.DESCRIPTION,),
            items=tuple(self.manifest.items),
        )
        wave_by_track = {
            track[ManifestKey.IDENTIFIER.key]: track.get(ManifestKey.WAVE.key)
            for track in self.manifest.content.get(ManifestKey.TRACKS.key) or ()
        }
        for section, key in (
            (PlanSection.WAVE, ManifestKey.WAVES),
            (PlanSection.TRACK, ManifestKey.TRACKS),
        ):
            listed = self.written.value_node(mapping=root, manifest_key=key)
            contents = self.manifest.content.get(key.key) or ()
            nodes = listed.value if contents else ()
            for node, content in zip(nodes, contents, strict=True):
                identifier = self.written.value_node(
                    mapping=node, manifest_key=ManifestKey.IDENTIFIER
                ).value
                yield from self._section(
                    section=section,
                    mapping=node,
                    content=content,
                    keys=(ManifestKey.NAME, ManifestKey.DESCRIPTION),
                    items=tuple(
                        item
                        for item in self.manifest.items
                        if identifier
                        in {
                            item.content.get(ManifestKey.TRACK.key),
                            wave_by_track.get(item.content.get(ManifestKey.TRACK.key)),
                        }
                    ),
                    identifier=identifier,
                )

    def _section(
        self,
        *,
        section: PlanSection,
        mapping: yaml.Node,
        content: Mapping[str, Any],
        keys: tuple[ManifestKey, ...],
        items: tuple[PlanItem, ...],
        identifier: str | None = None,
    ) -> Iterator[WrittenSection]:
        """
        :param section: A part of the plan.
        :param mapping: The part as written.
        :param content: The part as parsed.
        :param keys: Where its texts are.
        :param items: The items it is about.
        :param identifier: Its id, if it has one.
        :return: The part, nothing where it has neither a text nor a day to be done by.
        """
        texts = self.dated_values(mapping=mapping, keys=keys)
        due_day = DueDay.from_content(content=content)
        if texts or due_day is not None:
            yield WrittenSection(
                manifest=self.manifest,
                section=section,
                dated_texts=texts,
                described_items=items,
                identifier=identifier,
                due_day=due_day,
            )


@dataclass(frozen=True, kw_only=True)
class StoredManifest:
    """
    A plan's manifest as the notes branch holds it, whether or not it can be read.
    """

    path: PurePosixPath
    """
    Where it lies from the notes branch's root.
    """

    text: str
    """
    Its text.
    """

    @property
    def identifier(self) -> str:
        """
        The id of the plan, by the directory its manifest lies in.
        """
        return self.path.parent.name

    @cached_property
    def content(self) -> Any:
        """
        What the text parses to, whatever that is.

        :raises yaml.YAMLError: If it is no YAML.
        """
        return yaml.safe_load(NamedTextStream(text=self.text, path=self.path))

    @cached_property
    def problems(self) -> tuple[str, ...]:
        """
        Why a check cannot read the plan, empty where it can.
        """
        problems = tuple(
            problem.error_message()
            for problem in PlanValidator(manifest=self.content).problems
            if isinstance(
                problem, (InvalidManifestRoot, UnknownStatus, InvalidWaitsFor)
            )
            or isinstance(problem, UnknownManifestValue)
            and problem.key in (ManifestKey.FOLDED_INTO, ManifestKey.DUE)
        )
        if not isinstance(self.content, dict):
            return problems
        untitled = (
            f"item {item.identifier!r} has no title"
            for item in self.manifest.items
            if not item.content.get(ManifestKey.TITLE.key)
        )
        return (*problems, *untitled)

    @property
    def manifest(self) -> PlanManifest:
        """
        The plan, of :attr:`content` that is a mapping.
        """
        return PlanManifest(content=self.content)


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
    def plans(self) -> tuple[WrittenPlan, ...]:
        """
        Every plan that can be read, in the order of their names.
        """
        return tuple(
            self._plan(stored=stored)
            for stored in self.manifests
            if not stored.problems
        )

    @property
    def unreadable(self) -> tuple[StoredManifest, ...]:
        """
        The plans that cannot be read.
        """
        return tuple(stored for stored in self.manifests if stored.problems)

    @cached_property
    def paths(self) -> tuple[PurePosixPath, ...]:
        """
        Every file of the plans, from the notes branch's root.
        """
        return self.git.paths_at(ProjectLocation.PLANS, commit=self.commit.object_hash)

    @cached_property
    def manifests(self) -> tuple[StoredManifest, ...]:
        """
        The manifest of every plan, in the order of their names.
        """
        return tuple(
            StoredManifest(
                path=path,
                text=self.git.run("show", f"{self.commit.object_hash}:{path}"),
            )
            for path in self.paths
            if path.name == PlanDocument.MANIFEST
        )

    @property
    def items(self) -> tuple[WrittenItem, ...]:
        """
        Every item of every plan.
        """
        return tuple(item for plan in self.plans for item in plan.items)

    @cached_property
    def listed_identifiers(self) -> frozenset[str]:
        """
        The id of every plan, item, wave and track.
        """
        return frozenset(
            identifier
            for plan in self.plans
            for identifier in (
                plan.manifest.identifier,
                *(item.item.identifier for item in plan.items),
                *(section.identifier for section in plan.sections),
            )
            if identifier is not None
        )

    def _plan(self, *, stored: StoredManifest) -> WrittenPlan:
        """
        :param stored: A manifest that can be read.
        :return: The plan.
        """
        dated = DatedManifest(
            manifest=stored.manifest,
            written=ManifestText.from_text(manifest_text=stored.text),
            line_dates=self._line_dates(path=stored.path),
        )
        roadmap_path = stored.path.with_name(PlanDocument.ROADMAP)
        roadmap = (
            self._roadmap_sections(manifest=stored.manifest, path=roadmap_path)
            if roadmap_path in self.paths
            else ()
        )
        return WrittenPlan(
            manifest=stored.manifest,
            items=dated.items,
            sections=(*dated.sections, *roadmap),
        )

    def _roadmap_sections(
        self, *, manifest: PlanManifest, path: PurePosixPath
    ) -> Iterator[WrittenSection]:
        """
        :param manifest: A plan.
        :param path: Its roadmap, from the notes branch's root.
        :return: Each entry of the roadmap, or each paragraph of one that is prose.
        """
        lines = self.git.run("show", f"{self.commit.object_hash}:{path}").splitlines()
        entries: list[list[int]] = [[]]
        for number, line in enumerate(lines):
            if not line.strip() or RoadmapLine.TITLE.matches(line=line):
                entries.append([])
                continue
            if RoadmapLine.ENTRY.matches(line=line):
                entries.append([])
            entries[-1].append(number)
        dates = self._line_dates(path=path)
        for entry in entries:
            if not entry:
                continue
            words = " ".join(lines[number] for number in entry).split()
            yield WrittenSection(
                manifest=manifest,
                section=PlanSection.ROADMAP,
                dated_texts=(
                    DatedText(
                        text=" ".join(words).removeprefix(RoadmapMarker.ENTRY),
                        written_at=max(dates[number] for number in entry),
                    ),
                ),
                described_items=tuple(manifest.items),
            )

    def _line_dates(self, *, path: PurePosixPath) -> tuple[datetime, ...]:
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
        return tuple(
            datetime.fromtimestamp(
                int(line.removeprefix(BlameLine.COMMIT_TIME)), tz=UTC
            )
            for line in blame.split("\n")
            if line.startswith(BlameLine.COMMIT_TIME)
        )


# %% what one repository's default branch can say something about


@dataclass(frozen=True, kw_only=True)
class OpenPlans:
    """
    The parts of plans whose work lands in one repository and has not yet.
    """

    written: WrittenPlans
    """
    Every plan.
    """

    repository: Repository
    """
    The repository.
    """

    @cached_property
    def items(self) -> tuple[WrittenItem, ...]:
        """
        The items not done, deferred ones included.
        """
        return tuple(
            item
            for item in self.written.items
            if item.item.status is not ItemStatus.DONE
            and item.repository == self.repository
        )

    @cached_property
    def active_items(self) -> tuple[WrittenItem, ...]:
        """
        The items someone is still going to do.
        """
        return tuple(item for item in self.items if item.open_items)

    @cached_property
    def parts(self) -> tuple[WrittenPart, ...]:
        """
        :attr:`active_items`, and the other parts of the plans that have any.
        """
        return (
            *self.active_items,
            *(
                section
                for plan in self.written.plans
                if plan.has_open_items
                for section in plan.sections
                if section.repository == self.repository
            ),
        )

    @cached_property
    def other_repositories(self) -> frozenset[Repository]:
        """
        The other repositories the plans name.
        """
        return frozenset(
            repository
            for plan in self.written.plans
            for repository in plan.manifest.repositories
        ) - {self.repository}
