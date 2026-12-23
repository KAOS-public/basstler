"""
Patching one item's fields in a manifest's raw text.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from typing import Any

import yaml

from basstler.plan.item_bootstrap.exceptions import (
    TopLevelKeyMissingError,
    UnknownItemError,
)
from basstler.plan.item_bootstrap.vocabulary import (
    BlockScalarStyle,
    ManifestLinePattern,
)
from basstler.plan.model import (
    ItemIndentation,
    ManifestKey,
    ValueStyle,
)

# %% patching one item's fields


@dataclass(kw_only=True)
class ManifestText:
    """
    A manifest's raw lines, patched by line so every untouched line survives byte for
    byte: comments, key order, string wrapping and quoting.
    """

    lines: list[str]
    """
    The manifest, split into lines.
    """

    @classmethod
    def from_text(cls, *, manifest_text: str) -> ManifestText:
        """
        :param manifest_text: The manifest's raw text.
        :return: The manifest, split into lines.
        """
        return cls(lines=manifest_text.split("\n"))

    @property
    def text(self) -> str:
        """
        The manifest's raw text.
        """
        return "\n".join(self.lines)

    @property
    def items_node(self) -> yaml.Node | None:
        """
        What YAML reads the manifest's items from, ``None`` when it does not set them.
        """
        return self.value_node(
            mapping=yaml.compose(self.text, Loader=yaml.SafeLoader),
            manifest_key=ManifestKey.ITEMS,
        )

    @staticmethod
    def value_node(
        *, mapping: yaml.Node, manifest_key: ManifestKey
    ) -> yaml.Node | None:
        """
        :param mapping: The mapping to look in.
        :param manifest_key: The key to look up.
        :return: What the mapping sets the key to, ``None`` when it does not set it.
        """
        return next(
            (value for key, value in mapping.value if key.value == manifest_key.key),
            None,
        )

    def item_block_bounds(self) -> list[tuple[int, int]]:
        """
        :return: The half-open line range of every item block, in manifest order; none
            when the items are not written one below the other.
        """
        items = self.items_node
        if items is None or not items.value or items.flow_style:
            return []
        starts = [self.item_opening_line(item=item) for item in items.value]
        after_items = self.text.count("\n", 0, items.end_mark.index)
        if items.end_mark.index == len(self.text):
            after_items = len(self.lines)
        last_line = max(
            index
            for index in range(starts[-1], after_items)
            if self.lines[index].strip()
            and not ManifestLinePattern.TOP_LEVEL_KEY.matches(line=self.lines[index])
        )
        end_of_items = next(
            (
                index
                for index in range(last_line + 1, after_items)
                if self.lines[index].strip()
            ),
            after_items,
        )
        return list(itertools.pairwise([*starts, end_of_items]))

    def item_opening_line(self, *, item: yaml.Node) -> int:
        """
        :param item: One of the manifest's items.
        :return: The line of the marker that opens it.
        """
        line = self.text.count("\n", 0, item.start_mark.index)
        while not self.lines[line].lstrip().startswith("-"):
            line -= 1
        return line

    def locate_item_block(
        self, *, plan_identifier: str, item_identifier: str
    ) -> tuple[int, int]:
        """
        Find one item's block.

        :param plan_identifier: The plan being edited, for the error message.
        :param item_identifier: The item's id.
        :raises UnknownItemError: If no block starts with that id.
        :return: The block's half-open line range.
        """
        block = self.item_block_named(item_identifier=item_identifier)
        if block is None:
            raise UnknownItemError(
                plan_identifier=plan_identifier, item_identifier=item_identifier
            )
        return block

    def item_block_named(self, *, item_identifier: str) -> tuple[int, int] | None:
        """
        :param item_identifier: The item's id, or its branch when it has no id.
        :return: The half-open line range of that item's block, or ``None`` when no
            block is that item's.
        """
        blocks = self.item_block_bounds()
        if not blocks:
            return None
        return next(
            (
                block
                for item, block in zip(self.items_node.value, blocks, strict=True)
                if not item.flow_style
                and self.identifier_of(item=item) == item_identifier
            ),
            None,
        )

    def identifier_of(self, *, item: yaml.Node) -> str | None:
        """
        :param item: One of the manifest's items.
        :return: The item's id, or its branch when it has no id.
        """
        name = self.value_node(
            mapping=item, manifest_key=ManifestKey.IDENTIFIER
        ) or self.value_node(mapping=item, manifest_key=ManifestKey.BRANCH)
        return None if name is None else name.value

    def top_level_section(self, *, key: str) -> tuple[int, int] | None:
        """
        :param key: A top-level manifest key.
        :return: The half-open line range from the key's line up to the next top-level
            key, or ``None`` when the manifest does not set the key.
        """
        starts = [
            index
            for index, line in enumerate(self.lines)
            if ManifestLinePattern.TOP_LEVEL_KEY.matches(line=line)
        ]
        return next(
            (
                (start, end)
                for start, end in itertools.pairwise([*starts, len(self.lines)])
                if self.lines[start].split(":", 1)[0] == key
            ),
            None,
        )

    def replace_lines(self, *, bounds: tuple[int, int], replacement: list[str]) -> str:
        """
        :param bounds: The half-open line range to replace.
        :param replacement: The lines to put in its place; empty removes the range.
        :return: The patched manifest text.
        """
        start, end = bounds
        return "\n".join(self.lines[:start] + replacement + self.lines[end:])

    def set_top_level_field(
        self, *, manifest_key: ManifestKey, value: Any, following: ManifestKey
    ) -> str:
        """
        Set a top-level scalar key, replacing its line where the manifest sets it and
        otherwise inserting it after the section of *following*.

        :param manifest_key: The key to set.
        :param value: Its value.
        :param following: The key whose section the new line follows.
        :raises TopLevelKeyMissingError: If the key is unset and the manifest does not
            set *following* either.
        :return: The patched manifest text.
        """
        line = manifest_key.render_scalar(value=value)
        existing = self.top_level_section(key=manifest_key.key)
        if existing is not None:
            start, _ = existing
            return self.replace_lines(bounds=(start, start + 1), replacement=[line])
        preceding = self.top_level_section(key=following.key)
        if preceding is None:
            raise TopLevelKeyMissingError(missing_key=following)
        start, end = preceding
        insertion = self.last_populated_line(start=start, end=end) + 1
        return self.replace_lines(bounds=(insertion, insertion), replacement=[line])

    def write_out_empty_items(self) -> str:
        """
        :return: The manifest text, where a bare ``items:`` key that no item block
            follows is written ``items: []``, which reads as no items and not as
            nothing.
        """
        section = self.top_level_section(key=ManifestKey.ITEMS.key)
        if section is None:
            return self.text
        start, end = section
        is_bare_key = self.lines[start].strip() == f"{ManifestKey.ITEMS.key}:"
        if not is_bare_key or any(line.strip() for line in self.lines[start + 1 : end]):
            return self.text
        return self.replace_lines(
            bounds=(start, start + 1), replacement=[f"{ManifestKey.ITEMS.key}: []"]
        )

    def item_indentation(
        self, *, block: tuple[int, int] | None = None
    ) -> ItemIndentation:
        """
        How this manifest indents its items, read off one item block so a written line
        lands beside its siblings and not under one.

        :param block: The half-open line range of the block to read, or ``None`` for the
            manifest's first item.
        :return: The block's indentation, or the default when the manifest has no item
            to read it from.
        """
        if block is None:
            bounds = self.item_block_bounds()
            if not bounds:
                return ItemIndentation()
            block = bounds[0]
        start, end = block
        marker_width = self.indentation_width(line=self.lines[start])
        field_width = next(
            self.indentation_width(line=line)
            for line in (
                self.without_marker(line_number=start),
                *self.lines[start + 1 : end],
            )
            if line.strip() and not line.lstrip().startswith("#")
        )
        return ItemIndentation(
            marker=" " * marker_width + "-".ljust(field_width - marker_width),
            field_indent=" " * field_width,
        )

    def without_marker(self, *, line_number: int) -> str:
        """
        :param line_number: The line that opens an item.
        :return: The line with a space in place of the item's marker, so that its field
            stands as the item's other fields do.
        """
        return self.lines[line_number].replace("-", " ", 1)

    def last_populated_line(self, *, start: int, end: int) -> int:
        """
        :param start: The block's first line.
        :param end: One past the block's last line.
        :return: The index of the block's last non-blank line.
        """
        return max(
            (index for index in range(start, end) if self.lines[index].strip()),
            default=start,
        )

    def set_item_fields(
        self,
        *,
        plan_identifier: str,
        item_identifier: str,
        values_by_key: dict[ManifestKey, Any],
    ) -> str:
        """
        Set each of *values_by_key* on one item, replacing every line an existing value
        occupies or inserting a new one.

        :param plan_identifier: The plan being edited.
        :param item_identifier: The item to patch.
        :param values_by_key: The value to write to each key, in insertion order, each
            in the form :meth:`ManifestKey.render` takes.
        :raises UnknownItemError: If the item has no block in the text.
        :return: The patched manifest text.
        """
        patched = ManifestText(lines=list(self.lines))
        lines = patched.lines
        start, end = patched.locate_item_block(
            plan_identifier=plan_identifier, item_identifier=item_identifier
        )
        indentation = patched.item_indentation(block=(start, end))
        for manifest_key, value in values_by_key.items():
            existing = patched.item_field_line(
                block=(start, end), manifest_key=manifest_key
            )
            rendered = (
                manifest_key.render(
                    value=value,
                    opening_the_item=existing == start,
                    indentation=indentation,
                )
                .rstrip("\n")
                .split("\n")
            )
            if existing is not None:
                replaced = patched.value_end(
                    key_line=existing,
                    key_indent=len(indentation.field_indent),
                    end=end,
                    manifest_key=manifest_key,
                )
                lines[existing:replaced] = rendered
                end += len(rendered) - (replaced - existing)
                continue
            insertion = next(
                (
                    index
                    for index in range(start, end)
                    if self.indentation_width(line=lines[index])
                    == len(indentation.field_indent)
                    and ManifestLinePattern.BLOCK_VALUE.matches(line=lines[index])
                ),
                patched.last_populated_line(start=start, end=end) + 1,
            )
            lines[insertion:insertion] = rendered
            end += len(rendered)
        return patched.text

    def item_field_line(
        self, *, block: tuple[int, int], manifest_key: ManifestKey
    ) -> int | None:
        """
        A key nested deeper in the item, and prose reading like the key, are not its
        field.

        :param block: The bounds of the item.
        :param manifest_key: The field to find.
        :return: The line the item's own field starts on, or ``None`` where it has none.
        """
        field_width = len(self.item_indentation(block=block).field_indent)
        start, end = block
        lines = [self.without_marker(line_number=start), *self.lines[start + 1 : end]]
        return next(
            (
                index
                for index, line in enumerate(lines, start=start)
                if self.indentation_width(line=line) == field_width
                and manifest_key.pattern.match(line)
            ),
            None,
        )

    def value_end(
        self, *, key_line: int, key_indent: int, end: int, manifest_key: ManifestKey
    ) -> int:
        """
        One past the last line a key's value occupies.

        A value written beneath its key owns every following line indented past the key.
        A block sequence also owns the entries at the key's own depth, since YAML lets
        them sit flush with their key.

        :param key_line: The line the key sits on.
        :param key_indent: How many columns stand before the key.
        :param end: One past the item block's last line.
        :param manifest_key: The key whose value is being measured.
        :return: One past the value's last line.
        """
        entries_sit_flush = manifest_key.style is ValueStyle.SEQUENCE
        last_value_line = key_line
        for index in range(key_line + 1, end):
            line = self.lines[index]
            if not line.strip():
                continue
            indent = self.indentation_width(line=line)
            if indent > key_indent:
                last_value_line = index
                continue
            if (
                indent < key_indent
                or not entries_sit_flush
                or not ManifestLinePattern.SEQUENCE_ENTRY.matches(line=line)
            ):
                break
            last_value_line = index
        return last_value_line + 1

    @staticmethod
    def indentation_width(*, line: str) -> int:
        """
        :param line: The line to measure.
        :return: How many columns its leading whitespace takes.
        """
        return len(line) - len(line.lstrip())

    def block_scalar_style(
        self, *, plan_identifier: str, item_identifier: str, manifest_key: ManifestKey
    ) -> BlockScalarStyle:
        """
        The style one item's key is written in, which parsing the manifest discards.

        :param plan_identifier: The plan being edited, for the error message.
        :param item_identifier: The item whose key to read.
        :param manifest_key: The key to read.
        :raises UnknownItemError: If the item has no block in the text.
        :return: :attr:`BlockScalarStyle.LITERAL` for a value opened with ``|``,
            otherwise :attr:`BlockScalarStyle.FOLDED`, which is also how a value written
            on the key's own line reads.
        """
        start, end = self.locate_item_block(
            plan_identifier=plan_identifier, item_identifier=item_identifier
        )
        key_line = self.item_field_line(block=(start, end), manifest_key=manifest_key)
        if key_line is None:
            return BlockScalarStyle.FOLDED
        indicator = self.lines[key_line].split(":", 1)[1].strip()
        if indicator.startswith(BlockScalarStyle.LITERAL.value):
            return BlockScalarStyle.LITERAL
        return BlockScalarStyle.FOLDED

    def add_item(self, *, block: str) -> str:
        """
        Add a rendered item block after the manifest's last item.

        :param block: The block to append, as :meth:`ItemRecordRequest.render_new_item`
            renders it.
        :return: The extended manifest text.
        """
        items = self.items_node
        if items is not None and not items.value:
            return self.replace_empty_items(items=items, block=block)
        bounds = self.item_block_bounds()
        insertion = bounds[-1][1] if bounds else len(self.lines)
        tail = "\n".join(self.lines[insertion:])
        head = "\n".join(self.lines[:insertion]).rstrip("\n")
        return f"{head}\n\n{block}{tail}"

    def replace_empty_items(self, *, items: yaml.Node, block: str) -> str:
        """
        Put a first item in place of an empty list or of nothing, keeping the key's
        comment.

        :param items: The empty value of the manifest's items.
        :param block: The rendered block of the item.
        :return: The extended manifest text.
        """
        text = self.text
        key = text[: items.start_mark.index].rstrip()
        comment, _, tail = text[items.end_mark.index :].partition("\n")
        separator = "\n" if tail.strip() else ""
        return f"{key}{comment}\n{block}{separator}{tail}"
