"""
Writing a changed plan so that only what changed differs in the file.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml

from basstler.plan.item_bootstrap.manifest_text import ManifestText
from basstler.plan.item_bootstrap.vocabulary import BlockScalarStyle
from basstler.plan.model import ManifestKey, PlanItem, PlanManifest
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger.
"""

# %% one replaced stretch of text


@dataclass(frozen=True, kw_only=True)
class TextReplacement:
    """
    A stretch of a text, and what is to stand in its place.
    """

    start: int
    """
    The position of the first character replaced.
    """

    end: int
    """
    The position after the last character replaced.
    """

    new_text: str = ""
    """
    What stands there instead.
    """


# %% the line breaks an edit does not count


class OtherLineBreak(StrEnum):
    """
    The characters YAML ends a line at beside a line feed.
    """

    CARRIAGE_RETURN = "\r"
    """
    Ends a line in a file of an old Mac, or together with a line feed on Windows.
    """

    NEXT_LINE = "\x85"
    """
    Ends a line in a text from a mainframe.
    """

    LINE_SEPARATOR = "\u2028"
    """
    Ends a line within a paragraph of Unicode text.
    """

    PARAGRAPH_SEPARATOR = "\u2029"
    """
    Ends a paragraph of Unicode text.
    """


# %% a changed plan


@dataclass(frozen=True, kw_only=True)
class ManifestChange:
    """
    A plan as it was written, and the plan it is to become: some items gone and counted,
    others with another status or depending on or waiting for less.
    """

    written_text: str
    """
    The manifest's text before the change.
    """

    changed_manifest: PlanManifest
    """
    The plan after the change.
    """

    def write(self, *, path: Path) -> None:
        """
        Write the changed plan with every line the change does not concern as it was, or
        whole, warning that its comments are lost, where that is not possible.

        :param path: Where to write it.
        """
        if self.has_single_places and self.reads_back:
            TextFile(path=path).write(text=self.edited_text)
            return
        logger.warning(
            f"The plan {self.changed_manifest.identifier} was written anew without its "
            "comments, as the way it is written leaves no single place to change"
        )
        self.changed_manifest.write(path=path)

    @property
    def has_single_places(self) -> bool:
        """
        Whether each value the change may concern is written once, on lines of its own
        or after its key. Only then does :attr:`edited_text` parse.
        """
        return (
            not any(line_break in self.written_text for line_break in OtherLineBreak)
            and not self.shares_values
            and self.sets_every_key_once
            and self.names_every_item_once
            and not self.has_block_scalar_status
        )

    @property
    def shares_values(self) -> bool:
        """
        Whether the text names, repeats or tags a value, or sets a key apart from its
        value, so that a change in one place may concern others.
        """
        return any(
            isinstance(token, (yaml.AnchorToken, yaml.AliasToken, yaml.TagToken))
            or (
                isinstance(token, yaml.KeyToken)
                and token.start_mark.index < token.end_mark.index
            )
            for token in yaml.scan(self.written_text, Loader=yaml.SafeLoader)
        )

    @property
    def sets_every_key_once(self) -> bool:
        """
        Whether the plan and each of its items has every key it is written with, none of
        them set again further down or taken in from another mapping.
        """
        plan = yaml.compose(self.written_text, Loader=yaml.SafeLoader)
        return self.has_keys_as_written(
            node=plan, content=self.manifest_before.content
        ) and all(
            self.has_keys_as_written(node=node, content=item.content)
            for node, item in self.written_items
        )

    @staticmethod
    def has_keys_as_written(*, node: yaml.Node, content: dict[str, Any]) -> bool:
        """
        :param node: A mapping as written.
        :param content: What it reads as.
        :return: Whether each key it is written with is one of its own.
        """
        return [key.value for key, _ in node.value] == [str(key) for key in content]

    @property
    def names_every_item_once(self) -> bool:
        """
        Whether no two items have the same identifier, so that each is found again in
        the changed plan.
        """
        identifiers = [item.identifier for item in self.manifest_before.items]
        return len(set(identifiers)) == len(identifiers)

    @property
    def has_block_scalar_status(self) -> bool:
        """
        Whether an item's status is written as a text on the lines below its key.
        """
        statuses = (
            self.written.value_node(mapping=node, manifest_key=ManifestKey.STATUS)
            for node, _ in self.written_items
        )
        return any(
            status is not None and status.style in BlockScalarStyle
            for status in statuses
        )

    @property
    def reads_back(self) -> bool:
        """
        Whether :attr:`edited_text` holds exactly the changed plan.
        """
        return PlanManifest.from_yaml(text=self.edited_text) == self.changed_manifest

    @cached_property
    def edited_text(self) -> str:
        """
        The written text with only the changed values replaced.
        """
        text = self.written_text
        for replacement in sorted(
            self.replacements, key=lambda replacement: replacement.start, reverse=True
        ):
            text = (
                f"{text[: replacement.start]}{replacement.new_text}"
                f"{text[replacement.end :]}"
            )
        return text

    @cached_property
    def written(self) -> ManifestText:
        """
        The written text, by its lines.
        """
        return ManifestText.from_text(manifest_text=self.written_text)

    @cached_property
    def manifest_before(self) -> PlanManifest:
        """
        The plan before the change.
        """
        return PlanManifest.from_yaml(text=self.written_text)

    @property
    def written_items(self) -> list[tuple[yaml.Node, PlanItem]]:
        """
        Every item as written, with what it reads as.
        """
        items = self.written.items_node
        if self.written.lists_no_items(items=items):
            return []
        return list(zip(items.value, self.manifest_before.items, strict=True))

    @property
    def replacements(self) -> Iterator[TextReplacement]:
        """
        Every stretch of the written text the change concerns.
        """
        remaining = {item.identifier: item for item in self.changed_manifest.items}
        loses_items = len(remaining) < len(self.written_items)
        if loses_items and self.written.items_node.flow_style:
            return
        for node, before in self.written_items:
            after = remaining.get(before.identifier)
            if after is None:
                yield self.removal_of_item(node=node)
            elif before.content != after.content:
                yield from self.status_replacements(
                    node=node, before=before, after=after
                )
                for manifest_key in (ManifestKey.DEPENDS_ON, ManifestKey.WAITS_FOR):
                    yield from self.reference_replacements(
                        manifest_key=manifest_key, node=node, before=before, after=after
                    )
        if (
            self.manifest_before.landed_item_count
            != self.changed_manifest.landed_item_count
        ):
            yield from self.landed_item_count_replacements()

    def removal_of_item(self, *, node: yaml.Node) -> TextReplacement:
        """
        :param node: An item written over lines of its own.
        :return: What takes the item out, with the blank lines that set it apart from
            what follows.
        """
        first, end = self.written.entry_bounds(entry=node)
        while end < len(self.written.lines) and not self.written.lines[end].strip():
            end += 1
        return self.removal_of_lines(first=first, end=end)

    def landed_item_count_replacements(self) -> Iterator[TextReplacement]:
        """
        :return: What gives the manifest its count of landed items: in place where it
            has one, otherwise on a line above the items, and nothing where their key
            does not open a line.
        """
        manifest_key = ManifestKey.LANDED_ITEM_COUNT
        count = self.changed_manifest.landed_item_count
        written = self.written.top_level_node(manifest_key=manifest_key)
        if written is not None:
            yield TextReplacement(
                start=written.start_mark.index,
                end=written.end_mark.index,
                new_text=str(count),
            )
            return
        items_key = self.written.key_node(
            mapping=yaml.compose(self.written_text, Loader=yaml.SafeLoader),
            manifest_key=ManifestKey.ITEMS,
        )
        items_line = self.written.line_at(index=items_key.start_mark.index)
        if items_key.start_mark.index != self.written.line_start(
            line_number=items_line
        ):
            return
        above_items = self.written.line_start(
            line_number=self.written.first_comment_above(line_number=items_line)
        )
        yield TextReplacement(
            start=above_items,
            end=above_items,
            new_text=f"{manifest_key.render_scalar(value=count)}\n",
        )

    def status_replacements(
        self, *, node: yaml.Node, before: PlanItem, after: PlanItem
    ) -> Iterator[TextReplacement]:
        """
        :param node: The item as written.
        :param before: The item before the change.
        :param after: The changed item.
        :return: What gives the item its status, where it is written with another.
        """
        written = self.written.value_node(mapping=node, manifest_key=ManifestKey.STATUS)
        status = after.content.get(ManifestKey.STATUS.key)
        if written is not None and before.content[ManifestKey.STATUS.key] != status:
            yield TextReplacement(
                start=written.start_mark.index,
                end=written.end_mark.index,
                new_text=status,
            )

    def reference_replacements(
        self,
        *,
        manifest_key: ManifestKey,
        node: yaml.Node,
        before: PlanItem,
        after: PlanItem,
    ) -> Iterator[TextReplacement]:
        """
        :param manifest_key: A key listing other work.
        :param node: The item as written.
        :param before: The item before the change.
        :param after: The changed item.
        :return: What takes the work the key no longer lists out of the text.
        """
        listed = before.content.get(manifest_key.key) or []
        remaining = after.content.get(manifest_key.key) or []
        if listed == remaining:
            return
        key = self.written.key_node(mapping=node, manifest_key=manifest_key)
        written = self.written.value_node(mapping=node, manifest_key=manifest_key)
        kept = [
            entry
            for entry, reference in zip(written.value, listed, strict=True)
            if reference in remaining
        ]
        if written.flow_style:
            entries = ", ".join(
                self.written_text[entry.start_mark.index : entry.end_mark.index]
                for entry in kept
            )
            yield TextReplacement(
                start=written.start_mark.index,
                end=written.end_mark.index,
                new_text=f"[{entries}]",
            )
            return
        if not kept:
            colon = self.written_text.index(":", key.end_mark.index)
            end_of_line = self.written_text.index("\n", colon)
            comment = self.written_text[colon + 1 : end_of_line].rstrip()
            yield TextReplacement(
                start=colon, end=end_of_line, new_text=f": []{comment}"
            )
        for entry in written.value:
            if entry not in kept:
                first, end = self.written.entry_bounds(entry=entry)
                yield self.removal_of_lines(first=first, end=end)

    def removal_of_lines(self, *, first: int, end: int) -> TextReplacement:
        """
        :param first: The first line to take out.
        :param end: The line after the last one to take out.
        :return: What takes them out.
        """
        return TextReplacement(
            start=self.written.line_start(line_number=first),
            end=self.written.line_start(line_number=end),
        )
