"""
Judging Markdown documentation whose python code blocks change.
"""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from basstler.git.base_and_head import BaseAndHead
from basstler.git.commit_range import FileVersions
from basstler.old_and_new import OldAndNew
from basstler.review_triage.comparison import (
    FileJudgment,
    FileNeedingReview,
    FileVerdict,
    JudgmentContext,
    MechanicalFile,
)
from basstler.review_triage.definitions import DefinitionIndex, SourceDefinitions
from basstler.review_triage.keyword_arguments import KeywordChange
from basstler.review_triage.markdown import MarkdownComparison
from basstler.review_triage.renames import RenameMap
from basstler.review_triage.triage import FileTriager

from basstler.text_file import TextFile

from .samples import MarkdownSample

# %% verdicts


def change_to(head: MarkdownSample) -> FileVersions:
    """
    :param head: A head version.
    :return: The change from the base version to it.
    """
    return FileVersions(
        paths=OldAndNew.from_unchanged(side=PurePosixPath("guide.md")),
        texts=BaseAndHead(
            base=TextFile(path=MarkdownSample.BASE).read(),
            head=TextFile(path=head).read(),
        ),
    )


def triaged(head: MarkdownSample) -> FileVerdict:
    """
    :param head: A head version.
    :return: The verdict on the change to it, the sample definitions as the base
        commit's.
    """
    definitions = TextFile(path=MarkdownSample.DEFINITIONS).read()
    context = JudgmentContext(
        renames=RenameMap(),
        definitions=BaseAndHead(
            base=DefinitionIndex(search=SourceDefinitions(texts=(definitions,))),
            head=DefinitionIndex(),
        ),
    )
    return FileTriager(context=context).triage(change=change_to(head))


# %% the judgment deciding a Markdown file


def test_a_markdown_file_is_judged_by_its_code_blocks_and_prose():
    """
    The Markdown judgment is more specific than the prose judgment for a ``.md`` file.
    """
    assert FileJudgment.most_applicable(change=change_to(MarkdownSample.HEAD)) is (
        MarkdownComparison
    )


# %% code blocks


def test_a_code_block_binding_as_before_is_mechanical():
    """
    Keywords naming the parameters a code block's call bound its arguments to are
    mechanical.
    """
    assert triaged(MarkdownSample.HEAD) == MechanicalFile(
        change=change_to(MarkdownSample.HEAD),
        kinds=frozenset({KeywordChange.KEYWORD_ARGUMENTS}),
    )


@pytest.mark.parametrize(
    "head",
    [
        MarkdownSample.HEAD_SWAPPED,
        MarkdownSample.HEAD_PROSE_CHANGED,
        MarkdownSample.HEAD_UNPARSABLE,
        MarkdownSample.HEAD_BLOCK_ADDED,
    ],
)
def test_a_change_that_may_differ_in_meaning_needs_review(head: MarkdownSample):
    """
    Keywords naming other parameters, reworded prose, a block that does not parse and a
    block added need review.
    """
    assert triaged(head) == FileNeedingReview(change=change_to(head))
