"""
Patching one item's fields in a manifest's raw text.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from typing import Any

import yaml

from basstler.plan.item_bootstrap.exceptions import (
    ItemInBracketsError,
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
)

NULL_TAG = "tag:yaml.org,2002:null"
"""
The tag YAML gives a value that is left empty or written ``null``.
"""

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

        :raises ItemInBracketsError: If that is neither a list nor empty.
        """
        items = self.top_level_node(manifest_key=ManifestKey.ITEMS)
        if not self.lists_no_items(items=items) and not isinstance(
            items, yaml.SequenceNode
        ):
            raise self.refusal_of_brackets(node=items)
        return items

    def top_level_node(self, *, manifest_key: ManifestKey) -> yaml.Node | None:
        """
        :param manifest_key: A top-level key.
        :return: What the manifest sets it to, ``None`` when it does not set it.
        """
        return self.value_node(
            mapping=yaml.compose(self.text, Loader=yaml.SafeLoader),
            manifest_key=manifest_key,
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

    @staticmethod
    def key_node(*, mapping: yaml.Node, manifest_key: ManifestKey) -> yaml.Node:
        """
        :param mapping: The mapping to look in.
        :param manifest_key: A key the mapping sets.
        :return: The key as written.
        """
        return next(key for key, _ in mapping.value if key.value == manifest_key.key)

    def item_block_bounds(self) -> list[tuple[int, int]]:
        """
        :return: The half-open line range of every item block, in manifest order; none
            when the items are not written one below the other.
        """
        items = self.items_node
        if self.lists_no_items(items=items) or items.flow_style:
            return []
        starts = [self.item_opening_line(item=item) for item in items.value]
        after_items = self.line_at(index=items.end_mark.index)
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

    @staticmethod
    def lists_no_items(*, items: yaml.Node | None) -> bool:
        """
        :param items: What the manifest's items are read from.
        :return: Whether that is an empty list or nothing at all.
        """
        return items is None or items.tag == NULL_TAG or not items.value

    def line_at(self, *, index: int) -> int:
        """
        :param index: A position in :attr:`text`.
        :return: The line it is on, counted from zero.
        """
        return self.text.count("\n", 0, index)

    def item_opening_line(self, *, item: yaml.Node) -> int:
        """
        :param item: One of the manifest's items.
        :return: The line of the marker that opens it.
        """
        line = self.line_at(index=item.start_mark.index)
        while not self.lines[line].lstrip().startswith("-"):
            line -= 1
        return line

    def line_start(self, *, line_number: int) -> int:
        """
        :param line_number: A line, counted from zero.
        :return: The position in :attr:`text` it starts at, one past the text's end for
            the line after the last.
        """
        return sum(len(line) + 1 for line in self.lines[:line_number])

    def entry_bounds(self, *, entry: yaml.Node) -> tuple[int, int]:
        """
        :param entry: An entry of a list written over several lines.
        :return: The half-open line range the entry is written on, with the comments
            directly above it and those below it indented deeper than its marker.
        """
        opening = self.item_opening_line(item=entry)
        end = self.closing_line(node=entry)
        marker_width = self.indentation_width(line=self.lines[opening])
        below = itertools.takewhile(
            lambda line_number: (
                not self.lines[line_number].strip()
                or (
                    self.is_comment(line_number=line_number)
                    and self.indentation_width(line=self.lines[line_number])
                    > marker_width
                )
            ),
            range(end + 1, len(self.lines)),
        )
        last = max((line for line in below if self.lines[line].strip()), default=end)
        return self.first_comment_above(line_number=opening), last + 1

    def closing_line(self, *, node: yaml.Node) -> int:
        """
        :param node: A value of the manifest.
        :return: The last line it is written on.
        """
        last = node
        while isinstance(last, yaml.CollectionNode) and not last.flow_style:
            last = last.value[-1]
            if isinstance(last, tuple):
                _, last = last
        return self.line_at(index=len(self.text[: last.end_mark.index].rstrip()))

    def first_comment_above(self, *, line_number: int) -> int:
        """
        :param line_number: A line that holds more than a comment.
        :return: The first of the comments directly above it that are indented no deeper
            than it, the line itself where it has none.
        """
        written_above = self.last_written_line(end=line_number)
        depth = self.indentation_width(line=self.lines[line_number])
        first = line_number
        while (
            first - 1 > written_above
            and self.is_comment(line_number=first - 1)
            and self.indentation_width(line=self.lines[first - 1]) <= depth
        ):
            first -= 1
        return first

    def is_comment(self, *, line_number: int) -> bool:
        """
        :param line_number: A line no value runs over.
        :return: Whether it holds a comment and nothing else.
        """
        return self.lines[line_number].lstrip().startswith("#")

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
        :raises ItemInBracketsError: If the item is not written over lines of its own.
        :return: The half-open line range of that item's block, or ``None`` when the
            manifest has no such item.
        """
        items = self.items_node
        if self.lists_no_items(items=items):
            return None
        position = next(
            (
                position
                for position, item in enumerate(items.value)
                if self.identifier_of(item=item) == item_identifier
            ),
            None,
        )
        if position is None:
            return None
        if items.flow_style or items.value[position].flow_style:
            raise self.refusal_of_brackets(node=items.value[position])
        return self.item_block_bounds()[position]

    def refusal_of_brackets(self, *, node: yaml.Node) -> ItemInBracketsError:
        """
        :param node: What is written in brackets or braces, or between them.
        :return: The refusal to edit it.
        """
        return ItemInBracketsError(
            line_number=self.line_at(index=node.start_mark.index) + 1
        )

    def identifier_of(self, *, item: yaml.Node) -> str | None:
        """
        :param item: One of the manifest's items.
        :return: The item's id, or its branch when it has no id.
        """
        names = [
            self.value_node(mapping=item, manifest_key=manifest_key)
            for manifest_key in (ManifestKey.IDENTIFIER, ManifestKey.BRANCH)
        ]
        return next(
            (
                name.value
                for name in names
                if name is not None and name.value and name.tag != NULL_TAG
            ),
            None,
        )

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

    def item_lines(
        self, *, block: tuple[int, int], indentation: ItemIndentation
    ) -> list[str]:
        """
        :param block: The half-open line range of an item.
        :param indentation: How the manifest the lines are for indents its items.
        :return: The item's lines, moved as a whole to where that manifest's list
            markers stand.
        """
        start, end = block
        marker_width = self.indentation_width(line=self.lines[start])
        target_width = self.indentation_width(line=indentation.marker)
        if marker_width == target_width:
            return self.lines[start:end]
        return [
            line and " " * target_width + line.removeprefix(" " * marker_width)
            for line in self.lines[start:end]
        ]

    def commented_item_bounds(self, *, item_identifier: str) -> tuple[int, int]:
        """
        :param item_identifier: The id of an item the manifest has.
        :raises ItemInBracketsError: If the item is not written over lines of its own.
        :return: The half-open line range of the item and the comments that are about
            it, as :meth:`entry_bounds` tells them from its neighbours'.
        """
        opening, _ = self.item_block_named(item_identifier=item_identifier)
        return self.entry_bounds(
            entry=next(
                item
                for item in self.items_node.value
                if self.item_opening_line(item=item) == opening
            )
        )

    def commented_item(
        self, *, item_identifier: str, indentation: ItemIndentation
    ) -> str:
        """
        :param item_identifier: The id of an item the manifest has.
        :param indentation: How the manifest the text is for indents its items.
        :return: The item with the comments about it, newline-terminated.
        """
        start, end = self.commented_item_bounds(item_identifier=item_identifier)
        opening, _ = self.item_block_named(item_identifier=item_identifier)
        width = self.indentation_width(line=indentation.marker)
        lines = [
            *(" " * width + line.lstrip() for line in self.lines[start:opening]),
            *self.item_lines(block=(opening, end), indentation=indentation),
        ]
        return "\n".join(lines) + "\n"

    def without_commented_item(self, *, item_identifier: str) -> str:
        """
        :param item_identifier: The id of an item the manifest has.
        :return: The manifest text without the item, the comments about it and the blank
            lines that set it apart.
        """
        start, end = self.commented_item_bounds(item_identifier=item_identifier)
        above = self.lines[start - 1]
        if not above.strip() or ManifestLinePattern.TOP_LEVEL_KEY.matches(line=above):
            end += sum(
                1
                for _ in itertools.takewhile(
                    lambda line: not line.strip(), self.lines[end:]
                )
            )
        return ManifestText.from_text(
            manifest_text=self.replace_lines(bounds=(start, end), replacement=[])
        ).write_out_empty_items()

    def shared_name_in_item(self, *, item_identifier: str) -> str | None:
        """
        :param item_identifier: The id of an item the manifest has.
        :return: The name of the first YAML anchor or alias in the item, ``None`` when
            it has none.
        """
        start, end = self.item_block_named(item_identifier=item_identifier)
        return next(
            (
                token.value
                for token in yaml.scan(self.text, Loader=yaml.SafeLoader)
                if isinstance(token, yaml.AnchorToken | yaml.AliasToken)
                and start <= token.start_mark.line < end
            ),
            None,
        )

    def with_values(self, *, text_by_value: dict[yaml.Node, str]) -> str:
        """
        :param text_by_value: What to write in place of each of the manifest's values.
        :return: The manifest text, every comment beside those values kept.
        """
        text = self.text
        for value, new_text in sorted(
            text_by_value.items(),
            key=lambda replacement: replacement[0].start_mark.index,
            reverse=True,
        ):
            end = len(text[: value.end_mark.index].rstrip())
            text = text[: value.start_mark.index] + new_text + text[end:]
        return text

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
            existing = patched.item_field_bounds(
                block=(start, end), manifest_key=manifest_key
            )
            rendered = (
                manifest_key.render(
                    value=value,
                    opening_the_item=existing is not None and existing[0] == start,
                    indentation=indentation,
                )
                .rstrip("\n")
                .split("\n")
            )
            if existing is not None:
                key_line, value_end = existing
                lines[key_line:value_end] = rendered
                end += len(rendered) - (value_end - key_line)
                if manifest_key.is_block_styled:
                    patched.align_comments(
                        start=key_line + len(rendered),
                        field_indent=indentation.field_indent,
                    )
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

    def align_comments(self, *, start: int, field_indent: str) -> None:
        """
        Move the comments on and right after a line out to the depth of an item's
        fields, where the value above cannot take them for its own text.

        :param start: The first line after the value.
        :param field_indent: What stands before the item's fields.
        """
        for index in range(start, len(self.lines)):
            comment = self.lines[index].strip()
            if not comment:
                continue
            if not comment.startswith("#"):
                return
            if self.indentation_width(line=self.lines[index]) > len(field_indent):
                self.lines[index] = f"{field_indent}{comment}"

    def item_field_bounds(
        self, *, block: tuple[int, int], manifest_key: ManifestKey
    ) -> tuple[int, int] | None:
        """
        A key nested deeper in the item, and prose reading like the key, are not its
        field.

        :param block: The bounds of the item.
        :param manifest_key: The field to find.
        :return: The half-open range from the field's key to the last line its value is
            written on, or ``None`` where the item has none.
        """
        start, end = block
        item = next(
            item
            for item in self.items_node.value
            if self.item_opening_line(item=item) == start
        )
        key_lines = [self.line_at(index=key.start_mark.index) for key, _ in item.value]
        return next(
            (
                (line, self.last_written_line(end=following) + 1)
                for (key, _), (line, following) in zip(
                    item.value, itertools.pairwise([*key_lines, end]), strict=True
                )
                if key.value == manifest_key.key
            ),
            None,
        )

    def last_written_line(self, *, end: int) -> int:
        """
        :param end: A line of the manifest.
        :return: The last line above it that holds more than a comment, where a line of
            a text that opens as a comment does is no comment; -1 where there is none.
        """
        end_index = len("\n".join(self.lines[:end]))
        last_index = max(
            (
                token.end_mark.index
                for token in yaml.scan(self.text, Loader=yaml.SafeLoader)
                if token.start_mark.index < token.end_mark.index
                and token.start_mark.index < end_index
            ),
            default=None,
        )
        if last_index is None:
            return -1
        return self.line_at(index=len(self.text[:last_index].rstrip()))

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
        bounds = self.item_field_bounds(block=(start, end), manifest_key=manifest_key)
        if bounds is None:
            return BlockScalarStyle.FOLDED
        indicator = self.lines[bounds[0]].split(":", 1)[1].strip()
        if indicator.startswith(BlockScalarStyle.LITERAL.value):
            return BlockScalarStyle.LITERAL
        return BlockScalarStyle.FOLDED

    def add_item(self, *, block: str) -> str:
        """
        Add a rendered item block after the manifest's last item.

        :param block: The block to append, as :meth:`ItemRecordRequest.render_new_item`
            renders it.
        :raises ItemInBracketsError: If the manifest writes its list of items in
            brackets.
        :return: The extended manifest text.
        """
        items = self.items_node
        if items is not None and self.lists_no_items(items=items):
            return self.replace_empty_items(items=items, block=block)
        if items is not None and items.flow_style:
            raise self.refusal_of_brackets(node=items)
        bounds = self.item_block_bounds()
        insertion = (
            self.entry_bounds(entry=items.value[-1])[1] if bounds else len(self.lines)
        )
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
