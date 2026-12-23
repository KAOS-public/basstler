"""
The corrections between two versions of a module: the smallest code that differs, with
what surrounds it.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from functools import cached_property
from pathlib import Path

import libcst

from basstler.code_learning.module_names import ModuleNames
from basstler.code_learning.shapes import NodeField, SyntaxShape
from basstler.code_learning.templates import ArgumentList
from basstler.code_modification.syntax import ExpressionSyntax
from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile

# %% a correction


@dataclass(frozen=True, kw_only=True)
class CodeVersions:
    """
    One file before and after a correction.
    """

    before: ModuleNames
    """
    The module before it.
    """

    after: ModuleNames
    """
    The module after it.
    """

    @classmethod
    def from_sources(
        cls, *, before: str, after: str, path: Path = Path("module.py")
    ) -> CodeVersions:
        """
        :param before: The file's text before the correction.
        :param after: Its text after.
        :param path: The file.
        :return: Both versions of the file.
        """
        return cls(
            before=ModuleNames(
                shape=SyntaxShape.from_node(node=libcst.parse_module(before)), path=path
            ),
            after=ModuleNames(
                shape=SyntaxShape.from_node(node=libcst.parse_module(after)), path=path
            ),
        )

    @classmethod
    def from_paths(cls, *, before: Path, after: Path) -> CodeVersions:
        """
        :return: The versions two files hold.
        """
        return cls.from_sources(
            before=TextFile(path=before).read(),
            after=TextFile(path=after).read(),
            path=before,
        )

    @classmethod
    def all_from_commit(
        cls, *, commit: str, git: GitCommandRunner
    ) -> list[CodeVersions]:
        """
        :param commit: A commit with one parent.
        :param git: Runs git in the repository.
        :return: The versions of each Python file the commit modified.
        """
        changed = git.run(
            "diff-tree",
            "-r",
            "--no-commit-id",
            "--name-only",
            "--diff-filter=M",
            commit,
        )
        return [
            cls.from_sources(
                before=git.run("show", f"{commit}^:{path}"),
                after=git.run("show", f"{commit}:{path}"),
                path=Path(path),
            )
            for path in changed.splitlines()
            if path.endswith(".py")
        ]

    def edits(self) -> list[Edit]:
        """
        :return: The smallest differing pieces of code, in the order of the source.
        """
        return list(
            EditFinder(versions=self).edits_between(
                before=self.before.shape, after=self.after.shape, enclosing=()
            )
        )


@dataclass(frozen=True, kw_only=True)
class Edit:
    """
    One expression or statement that a correction replaced by another.
    """

    before: SyntaxShape
    """
    The code replaced.
    """

    after: SyntaxShape
    """
    The code that took its place.
    """

    enclosing: tuple[SyntaxShape, ...]
    """
    The code around :attr:`before` that is an expression or a statement of one line,
    innermost first, as it was before the correction.
    """

    versions: CodeVersions
    """
    The file the correction was made in.
    """

    @cached_property
    def widened(self) -> Edit | None:
        """
        The same correction seen as a change of the code directly around it, ``None``
        where a whole statement is replaced.
        """
        if not self.enclosing:
            return None
        outer, *further = self.enclosing
        return replace(
            self,
            before=outer,
            after=outer.with_replaced(replacements={id(self.before): self.after}),
            enclosing=tuple(further),
        )

    @cached_property
    def calling(self) -> Edit | None:
        """
        :attr:`widened`, where the code is passed as an argument of a call by its name.
        """
        wider = self.widened
        if wider is None or wider.before.kind is not libcst.Call:
            return None
        called = wider.before.fields[NodeField.CALLED]
        if self.before is called or called.dotted_name is None:
            return None
        return wider

    @cached_property
    def size(self) -> int:
        """
        How many syntax nodes the larger side has.
        """
        return max(self.before.size, self.after.size)


# %% finding them


@dataclass(frozen=True, kw_only=True)
class EditFinder:
    """
    Compares two versions of a module.
    """

    versions: CodeVersions
    """
    The versions.
    """

    def edits_between(
        self,
        *,
        before: SyntaxShape,
        after: SyntaxShape,
        enclosing: tuple[SyntaxShape, ...],
    ) -> Iterator[Edit]:
        """
        :param before: Code before the correction.
        :param after: The code at the same place after it.
        :param enclosing: The expressions and the statement around *before*.
        :return: The smallest edits that turn one into the other; statements added,
            removed or replaced by another number of them give none.
        """
        if before == after:
            return
        replaceable = (before.is_expression and after.is_expression) or (
            before.is_statement and after.is_statement
        )
        around = (before, *enclosing) if replaceable else enclosing
        pairs = self.paired_children(before=before, after=after)
        if pairs is None:
            if not replaceable:
                return
            settled = before.kind is libcst.Call and after.kind is libcst.Call
            aligned = (
                self.aligned_arguments(before=before, after=after) if settled else []
            )
            for old, new in aligned:
                yield from self.edits_between(before=old, after=new, enclosing=around)
            yield Edit(
                before=before,
                after=after.with_replaced(
                    replacements={id(new): old for old, new in aligned}
                ),
                enclosing=enclosing,
                versions=self.versions,
            )
            return
        for old, new in pairs:
            yield from self.edits_between(before=old, after=new, enclosing=around)

    def paired_children(
        self, *, before: SyntaxShape, after: SyntaxShape
    ) -> list[tuple[SyntaxShape, SyntaxShape]] | None:
        """
        :return: The parts of both that take the same place; ``None`` where they differ
            in more than such parts, so that the whole is what was replaced.
        """
        if before.kind is not after.kind:
            return None
        pairs: list[tuple[SyntaxShape, SyntaxShape]] = []
        for (name, old), (_, new) in zip(before.content, after.content, strict=True):
            if old == new:
                continue
            if name in (NodeField.ATTRIBUTE_NAME, NodeField.KEYWORD, "body") and (
                not isinstance(old, tuple)
                and not (name == "body" and isinstance(old, SyntaxShape))
            ):
                return None
            if isinstance(old, SyntaxShape) and isinstance(new, SyntaxShape):
                if name == NodeField.CALLED and self.is_renamed(old=old, new=new):
                    return None
                if (
                    before.kind is libcst.ConcatenatedString
                    and old.kind is not new.kind
                ):
                    return None
                pairs.append((old, new))
                continue
            if not isinstance(old, tuple) or not isinstance(new, tuple):
                return None
            if name == "body":
                pairs.extend(self.paired_statements(before=old, after=new))
                continue
            if len(old) != len(new):
                return None
            pairs.extend(
                (item, other)
                for item, other in zip(old, new, strict=True)
                if item != other
            )
            if any(
                self.keywords(item=item) != self.keywords(item=other)
                for item, other in zip(old, new, strict=True)
            ):
                return None
        return pairs

    @staticmethod
    def is_renamed(*, old: SyntaxShape, new: SyntaxShape) -> bool:
        """
        :param old: What a call called.
        :param new: What it calls now.
        :return: Whether that has another name, so that its arguments may mean something
            else and the call is what was replaced.
        """
        return (
            ExpressionSyntax(expression=old.node).final_name
            != ExpressionSyntax(expression=new.node).final_name
        )

    @staticmethod
    def keywords(*, item: SyntaxShape) -> tuple[object, object]:
        """
        :param item: An item of a sequence.
        :return: How it is passed, where it is an argument.
        """
        return item.fields.get(NodeField.KEYWORD), item.fields.get("star")

    @classmethod
    def paired_statements(
        cls, *, before: tuple[SyntaxShape, ...], after: tuple[SyntaxShape, ...]
    ) -> list[tuple[SyntaxShape, SyntaxShape]]:
        """
        :return: The statements of two bodies that were changed one for one; imports
            and other statements that came or went beside them are no part of a pair.
        """
        pairs: list[tuple[SyntaxShape, SyntaxShape]] = []
        matcher = SequenceMatcher(a=before, b=after, autojunk=False)
        for tag, start, end, other_start, other_end in matcher.get_opcodes():
            if tag != "replace":
                continue
            old, new = (
                [shape for shape in block if not cls.imports_only(shape=shape)]
                for block in (before[start:end], after[other_start:other_end])
            )
            if len(old) == len(new):
                pairs.extend(zip(old, new, strict=True))
                continue
            definitions = {
                shape.fields[NodeField.BOUND_NAME]: shape
                for shape in new
                if NodeField.BOUND_NAME in shape.fields
            }
            pairs.extend(
                (shape, definitions[shape.fields[NodeField.BOUND_NAME]])
                for shape in old
                if shape.fields.get(NodeField.BOUND_NAME) in definitions
            )
        return pairs

    @staticmethod
    def imports_only(*, shape: SyntaxShape) -> bool:
        """
        :param shape: A statement.
        :return: Whether it is a line that only imports.
        """
        return shape.kind is libcst.SimpleStatementLine and all(
            issubclass(statement.kind, libcst.Import | libcst.ImportFrom)
            for statement in shape.fields["body"]
        )

    @staticmethod
    def aligned_arguments(
        *, before: SyntaxShape, after: SyntaxShape
    ) -> list[tuple[SyntaxShape, SyntaxShape]]:
        """
        :param before: A call.
        :param after: The call at the same place after the correction.
        :return: The values both pass the same way that differ, where both call the same
            but pass other arguments: each is a correction of its own.
        """
        if before.fields[NodeField.CALLED] != after.fields[NodeField.CALLED]:
            return []
        old, new = (
            ArgumentList(arguments=call.fields[NodeField.ARGUMENTS])
            for call in (before, after)
        )
        if len(old.positional) != len(new.positional):
            return []
        passed_alike = [
            *zip(old.positional, new.positional, strict=True),
            *(
                (argument, new.by_keyword[keyword])
                for keyword, argument in old.by_keyword.items()
                if keyword in new.by_keyword
            ),
        ]
        return [
            (first.fields[NodeField.VALUE], second.fields[NodeField.VALUE])
            for first, second in passed_alike
            if first != second
        ]
