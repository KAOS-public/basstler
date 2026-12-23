"""
Writing a changed plan so that only what changed differs in the file.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import yaml

from basstler.plan.item_bootstrap.manifest_text import ManifestText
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


# %% a changed plan


@dataclass(frozen=True, kw_only=True)
class ManifestChange:
    """
    A plan as it was written, and the plan it is to become: some items gone and counted,
    others with another status or fewer dependencies.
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
        if not self.shares_values and self.reads_back:
            TextFile(path=path).write(text=self.edited_text)
            return
        logger.warning(
            f"{path.as_posix()} was written anew without its comments, as the way it "
            "is written leaves no single place to change"
        )
        self.changed_manifest.write(path=path)

    @property
    def shares_values(self) -> bool:
        """
        Whether the text names, repeats or tags a value, so that a change in one place
        may concern others.
        """
        return any(
            isinstance(token, (yaml.AnchorToken, yaml.AliasToken, yaml.TagToken))
            for token in yaml.scan(self.written_text, Loader=yaml.SafeLoader)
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

    @property
    def replacements(self) -> Iterator[TextReplacement]:
        """
        Every stretch of the written text the change concerns.
        """
        items = self.written.items_node
        if self.written.lists_no_items(items=items):
            return
        before_change = PlanManifest.from_yaml(text=self.written_text)
        remaining = {item.identifier: item for item in self.changed_manifest.items}
        if items.flow_style and len(remaining) < len(before_change.items):
            return
        for node, before in zip(items.value, before_change.items, strict=True):
            after = remaining.get(before.identifier)
            if after is None:
                yield self.removal_of_item(node=node)
            elif before.content != after.content:
                yield from self.status_replacements(node=node, item=after)
                yield from self.dependency_replacements(
                    node=node, before=before, after=after
                )
        if before_change.landed_item_count != self.changed_manifest.landed_item_count:
            yield self.landed_item_count_replacement()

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

    def landed_item_count_replacement(self) -> TextReplacement:
        """
        :return: What gives the manifest its count of landed items: in place where it
            has one, otherwise on a line above the items.
        """
        manifest_key = ManifestKey.LANDED_ITEM_COUNT
        count = self.changed_manifest.landed_item_count
        written = self.written.top_level_node(manifest_key=manifest_key)
        if written is not None:
            return TextReplacement(
                start=written.start_mark.index,
                end=written.end_mark.index,
                new_text=str(count),
            )
        items_line, _ = self.written.top_level_section(key=ManifestKey.ITEMS.key)
        above_items = self.written.line_start(
            line_number=self.written.first_comment_above(line_number=items_line)
        )
        return TextReplacement(
            start=above_items,
            end=above_items,
            new_text=f"{manifest_key.render_scalar(value=count)}\n",
        )

    def status_replacements(
        self, *, node: yaml.Node, item: PlanItem
    ) -> Iterator[TextReplacement]:
        """
        :param node: The item as written.
        :param item: The changed item.
        :return: What gives the item its status, where it is written with another.
        """
        written = self.written.value_node(mapping=node, manifest_key=ManifestKey.STATUS)
        status = item.content.get(ManifestKey.STATUS.key)
        if written is not None and written.value != status:
            yield TextReplacement(
                start=written.start_mark.index,
                end=written.end_mark.index,
                new_text=status,
            )

    def dependency_replacements(
        self, *, node: yaml.Node, before: PlanItem, after: PlanItem
    ) -> Iterator[TextReplacement]:
        """
        :param node: The item as written.
        :param before: The item before the change.
        :param after: The changed item.
        :return: What takes the dependencies the item no longer has out of the text.
        """
        if before.dependencies == after.dependencies:
            return
        key, written = next(
            (key, value)
            for key, value in node.value
            if key.value == ManifestKey.DEPENDS_ON.key
        )
        kept = [
            entry
            for entry, dependency in zip(
                written.value, before.dependencies, strict=True
            )
            if dependency in after.dependencies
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
            yield TextReplacement(start=colon, end=colon + 1, new_text=": []")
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
