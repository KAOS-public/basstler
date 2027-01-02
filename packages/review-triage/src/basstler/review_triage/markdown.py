"""
Judging Markdown documentation, whose python code blocks are compared as code and the
rest as prose.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.git.base_and_head import BaseAndHead
from basstler.class_property import classproperty
from basstler.review_triage.comparison import (
    ChangeKind,
    ChangeKinds,
    FileSuffix,
    JudgmentContext,
    ProseComparison,
)
from basstler.review_triage.keyword_arguments import KeywordArgumentComparison
from basstler.review_triage.markdown_document import CodeBlockGroup, MarkdownPattern
from basstler.review_triage.python_source import PythonSource

# %% splitting a document


@dataclass(frozen=True, kw_only=True)
class SplitMarkdown:
    """
    A Markdown document in its python code blocks and the prose around them.
    """

    prose: str
    """
    The document with each python code block replaced by
    :attr:`code_block_placeholder`.
    """

    code_blocks: tuple[str, ...]
    """
    The content of each python code block, in document order.
    """

    @classproperty
    def code_block_placeholder(cls) -> str:
        """
        What stands for a code block in the prose around it.
        """
        return "\0code block\0"

    @classmethod
    def from_text(cls, *, text: str) -> SplitMarkdown:
        """
        :param text: A Markdown document.
        :return: It split into its python code blocks and the prose around them.
        """
        pattern = MarkdownPattern.CODE_BLOCK.value
        return cls(
            prose=pattern.sub(cls.code_block_placeholder, text),
            code_blocks=tuple(
                match[CodeBlockGroup.CODE] for match in pattern.finditer(text)
            ),
        )


# %% the judgment


@dataclass(frozen=True, kw_only=True)
class MarkdownComparison(ProseComparison):
    """
    Compares Markdown by its python code blocks as code and the rest as prose.
    """

    @classproperty
    def suffixes(cls) -> frozenset[str]:
        """
        Markdown's alone of :attr:`ProseComparison.suffixes`.
        """
        return frozenset({FileSuffix.MARKDOWN})

    @classproperty
    def kinds(cls) -> ChangeKinds:
        """
        :attr:`ProseComparison.kinds`, and those of :class:`KeywordArgumentComparison`
        in the code blocks.
        """
        return ProseComparison.kinds | KeywordArgumentComparison.kinds

    def text_changes(
        self, *, base_text: str, head_text: str, context: JudgmentContext
    ) -> ChangeKinds | None:
        """
        :meth:`ProseComparison.text_changes` of the text around the code blocks, each
        code block compared as :class:`KeywordArgumentComparison` compares code.
        """
        base = SplitMarkdown.from_text(text=base_text)
        head = SplitMarkdown.from_text(text=head_text)
        if len(base.code_blocks) != len(head.code_blocks):
            return None
        kinds = super().text_changes(
            base_text=base.prose, head_text=head.prose, context=context
        )
        if kinds is None:
            return None
        kinds = set(kinds)
        for base_block, head_block in zip(
            base.code_blocks, head.code_blocks, strict=True
        ):
            block_kinds = self.block_changes(
                base_block=base_block, head_block=head_block, context=context
            )
            if block_kinds is None:
                return None
            kinds |= block_kinds
        return frozenset(kinds)

    @staticmethod
    def block_changes(
        *, base_block: str, head_block: str, context: JudgmentContext
    ) -> ChangeKinds | None:
        """
        :param base_block: A code block's content in the base commit.
        :param head_block: The same block's content in the head commit.
        :param context: What the judgment may consult about the pull request.
        :return: What the change consists of, ``None`` when it is not provably
            mechanical.
        """
        if base_block == head_block:
            return ChangeKind.no_change
        base = PythonSource.from_text(text=base_block)
        head = PythonSource.from_text(text=head_block)
        if not (base.parses and head.parses):
            return None
        return KeywordArgumentComparison().source_changes(
            base=base, head=head, context=context
        )
