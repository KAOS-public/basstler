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
        self, *, texts: BaseAndHead[str], context: JudgmentContext
    ) -> ChangeKinds | None:
        """
        :meth:`ProseComparison.text_changes` of the text around the code blocks, each
        code block compared as :class:`KeywordArgumentComparison` compares code.
        """
        documents = texts.apply_to_each(
            function=lambda text: SplitMarkdown.from_text(text=text)
        )
        if len(documents.base.code_blocks) != len(documents.head.code_blocks):
            return None
        kinds = super().text_changes(
            texts=documents.apply_to_each(function=lambda document: document.prose),
            context=context,
        )
        if kinds is None:
            return None
        kinds = set(kinds)
        for base_block, head_block in zip(
            documents.base.code_blocks, documents.head.code_blocks, strict=True
        ):
            block_kinds = self.block_changes(
                blocks=BaseAndHead(base=base_block, head=head_block), context=context
            )
            if block_kinds is None:
                return None
            kinds |= block_kinds
        return frozenset(kinds)

    @staticmethod
    def block_changes(
        *, blocks: BaseAndHead[str], context: JudgmentContext
    ) -> ChangeKinds | None:
        """
        :param blocks: A code block's content in each commit.
        :param context: What the judgment may consult about the pull request.
        :return: What the change consists of, ``None`` when it is not provably
            mechanical.
        """
        if blocks.base == blocks.head:
            return ChangeKind.no_change
        sources = blocks.apply_to_each(
            function=lambda block: PythonSource.from_text(text=block)
        )
        if not all(source.parses for source in sources):
            return None
        return KeywordArgumentComparison().source_changes(
            sources=sources, context=context
        )
