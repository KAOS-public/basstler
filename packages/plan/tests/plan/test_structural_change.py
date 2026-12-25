"""
Tests for the structural change proposal: the edits it names, rendered on a tracking
issue and read back from the comment GitHub stores.
"""

from __future__ import annotations

import pytest
from pydantic import TypeAdapter, ValidationError

from basstler.github.exceptions import RepeatedYAMLKey, SectionIsNotACodeBlock
from basstler.markdown_code_block import CodeBlockLanguage
from basstler.plan.difficulty import ItemDifficulty
from basstler.plan.exceptions import (
    ProposalIsNotAsRendered,
    ProposalTooLong,
    ReasonIsNotPlainProse,
)
from basstler.plan.structural_change import (
    MAXIMUM_BODY_LENGTH,
    AnyPlanEdit,
    DependenciesRewired,
    ItemAdded,
    ItemMoved,
    ItemRemoved,
    ItemRescoped,
    StructuralChangeProposalPost,
)
from basstler.plan.work_classification import WorkKind
from basstler.text_file import TextFile

from basstler_testing.constants.paths import StructuralChangeProposalSnippet

# %% a proposal making one edit of every kind

PROPOSAL = StructuralChangeProposalPost(
    reason=(
        "Thread replies need their own template before intake can read them,"
        " so they become an item."
    ),
    edits=(
        ItemAdded(
            item="thread-templates",
            title="Every review-thread reply is a template",
            track="templates",
            difficulty=ItemDifficulty.ROUTINE,
            kind=WorkKind.FEATURE,
            depends_on=("github-post-templates",),
        ),
        ItemRemoved(item="old-experiment"),
        ItemMoved(item="feedback-intake", track="intake", plan="experiments"),
        ItemRescoped(
            item="proposal-template",
            title="A structural change proposal names each edit",
            notes="Parses back from a comment.",
        ),
        DependenciesRewired(
            item="feedback-intake",
            depends_on=("proposal-template", "thread-templates"),
        ),
    ),
)
"""
The proposal :attr:`StructuralChangeProposalSnippet.POSTED` holds.
"""

# %% reading back


def test_a_posted_proposal_reads_as_the_edits_it_lists():
    """
    A proposal as GitHub stores its comment reads back as each edit it names, in order.
    """
    posted = TextFile(path=StructuralChangeProposalSnippet.POSTED).read()

    assert StructuralChangeProposalPost.from_markdown(markdown=posted) == PROPOSAL


def test_a_proposal_reads_back_from_its_markdown():
    """
    Reading a proposal's Markdown gives the proposal back.
    """
    assert (
        StructuralChangeProposalPost.from_markdown(markdown=PROPOSAL.markdown)
        == PROPOSAL
    )


@pytest.mark.parametrize(
    "edit",
    [
        ItemRemoved(item="old-experiment"),
        ItemMoved(item="feedback-intake", track="intake"),
        ItemRescoped(item="proposal-template", title="Names each edit"),
    ],
    ids=["removed", "moved within the plan", "rescoped keeping its notes"],
)
def test_an_edit_leaving_out_what_it_does_not_change_reads_back(edit):
    """
    An edit reads back with the optional fields it leaves out still left out.
    """
    proposal = StructuralChangeProposalPost(reason="One edit.", edits=(edit,))

    assert (
        StructuralChangeProposalPost.from_markdown(markdown=proposal.markdown)
        == proposal
    )


def test_plan_edits_written_as_prose_are_refused():
    """
    Edits written by hand instead of in the section's code block are not read.
    """
    prose = TextFile(path=StructuralChangeProposalSnippet.PROSE_EDITS).read()

    with pytest.raises(SectionIsNotACodeBlock):
        StructuralChangeProposalPost.from_markdown(markdown=prose)


def test_plan_edits_split_over_two_code_blocks_are_refused():
    """
    Edits split over two code blocks are not read as one block.
    """
    split = TextFile(path=StructuralChangeProposalSnippet.TWO_CODE_BLOCKS).read()

    with pytest.raises(SectionIsNotACodeBlock):
        StructuralChangeProposalPost.from_markdown(markdown=split)


def test_an_edit_setting_a_key_twice_is_refused():
    """
    Two edits run together by a missing dash are refused instead of losing the first.
    """
    run_together = TextFile(path=StructuralChangeProposalSnippet.REPEATED_KEY).read()

    with pytest.raises(RepeatedYAMLKey) as refusal:
        StructuralChangeProposalPost.from_markdown(markdown=run_together)
    assert refusal.value.key == "item"


@pytest.mark.parametrize(
    "snippet",
    [
        StructuralChangeProposalSnippet.SIGNED,
        StructuralChangeProposalSnippet.SIGNED_WITH_SESSION_LINK,
        StructuralChangeProposalSnippet.SIGNED_WITH_COMMAND_LINE_LINK,
        StructuralChangeProposalSnippet.SIGNED_WITHOUT_RULE,
    ],
    ids=[
        "linking Claude Code",
        "linking the session",
        "linking the command line",
        "without a rule",
    ],
)
def test_a_proposal_a_session_signed_reads_back(snippet):
    """
    A proposal reads back without the footer a session ends its comment with.
    """
    signed = TextFile(path=snippet).read()

    assert StructuralChangeProposalPost.from_markdown(
        markdown=signed
    ) == StructuralChangeProposalPost(
        reason="An item leaves the plan.", edits=(ItemRemoved(item="old-experiment"),)
    )


def test_plan_edits_followed_by_prose_are_refused():
    """
    An edit written as prose below the code block is refused instead of being lost.
    """
    followed = TextFile(path=StructuralChangeProposalSnippet.PROSE_AFTER_EDITS).read()

    with pytest.raises(SectionIsNotACodeBlock):
        StructuralChangeProposalPost.from_markdown(markdown=followed)


def test_an_edit_holding_a_key_no_edit_reads_is_refused():
    """
    An edit naming a key its kind does not read is refused instead of losing the key.
    """
    misspelled = TextFile(path=StructuralChangeProposalSnippet.UNKNOWN_KEY).read()

    with pytest.raises(ValidationError):
        StructuralChangeProposalPost.from_markdown(markdown=misspelled)


@pytest.mark.parametrize(
    "snippet",
    [
        StructuralChangeProposalSnippet.PROSE_BEFORE_REASON,
        StructuralChangeProposalSnippet.FENCE_INSIDE_TEXT,
    ],
    ids=["an edit in prose above the reason", "a fence inside an edit's notes"],
)
def test_a_proposal_showing_something_else_than_it_reads_as_is_refused(snippet):
    """
    A comment whose page does not show exactly what would be read from it is refused.
    """
    with pytest.raises(ProposalIsNotAsRendered):
        StructuralChangeProposalPost.from_markdown(
            markdown=TextFile(path=snippet).read()
        )


def test_edits_hidden_by_a_comment_in_the_reason_are_refused():
    """
    Edits an HTML comment opened in the reason hides on the page are not read.
    """
    hidden = TextFile(path=StructuralChangeProposalSnippet.COMMENT_HIDING_EDITS).read()

    with pytest.raises(ReasonIsNotPlainProse):
        StructuralChangeProposalPost.from_markdown(markdown=hidden)


def test_a_proposal_spaced_differently_reads_back():
    """
    Line breaks as Windows writes them and further blank lines change nothing.
    """
    spaced = PROPOSAL.markdown.replace("\n\n", "\n\n\n").replace("\n", "\r\n")

    assert StructuralChangeProposalPost.from_markdown(markdown=spaced) == PROPOSAL


# %% what a proposal may hold


@pytest.mark.parametrize(
    "reason",
    [
        "see\n\n<!-- x",
        "see <details>",
        "see\n\n```math",
        "see\n\n~~~",
        "see\n\n[note]: # (hidden)",
        "as @someone asked",
        "as _@someone_ asked",
        f"see\n\n{StructuralChangeProposalPost.sections['edits'].heading}\n\nbelow",
    ],
)
def test_a_reason_that_does_more_than_show_its_text_is_refused(reason):
    """
    A reason hiding text, mentioning an account or opening another section is refused.
    """
    with pytest.raises(ReasonIsNotPlainProse):
        StructuralChangeProposalPost(reason=reason, edits=PROPOSAL.edits)


@pytest.mark.parametrize(
    "reason",
    [
        "Fewer than 3 (a < b) items, see #12:\n\n- `first`\n- [second](https://example.org)",
        "\n Two\r\nlines\u2028and a third \n",
    ],
    ids=["Markdown", "unusual line breaks and blank ends"],
)
def test_a_reason_in_prose_reads_back(reason):
    """
    A proposal whose reason only shows its text reads back as it was built.
    """
    proposal = StructuralChangeProposalPost(reason=reason, edits=PROPOSAL.edits)

    assert (
        StructuralChangeProposalPost.from_markdown(markdown=proposal.markdown)
        == proposal
    )


@pytest.mark.parametrize(
    "build",
    [
        lambda: StructuralChangeProposalPost(reason=" \n", edits=PROPOSAL.edits),
        lambda: StructuralChangeProposalPost(reason="No edit.", edits=()),
        lambda: ItemRemoved(item=" "),
        lambda: DependenciesRewired(item="a", depends_on=("",)),
    ],
    ids=["reason", "edits", "item", "dependency"],
)
def test_a_proposal_leaving_something_blank_is_refused(build):
    """
    A proposal without a reason or an edit, or naming an item by nothing, is refused.
    """
    with pytest.raises(ValidationError):
        build()


def test_an_added_item_without_its_kind_is_refused():
    """
    An added item says what it does to the code, which a save requires by default.
    """
    with pytest.raises(ValidationError):
        ItemAdded(
            item="a",
            title="A new item",
            track="templates",
            difficulty=ItemDifficulty.ROUTINE,
            depends_on=(),
        )


def test_a_proposal_longer_than_github_takes_is_refused():
    """
    A proposal is built up to the longest body GitHub takes, and refused above it.
    """
    room = MAXIMUM_BODY_LENGTH - len(PROPOSAL.markdown) + len(PROPOSAL.reason)
    longest = StructuralChangeProposalPost(reason="a" * room, edits=PROPOSAL.edits)

    assert len(longest.markdown) == MAXIMUM_BODY_LENGTH
    with pytest.raises(ProposalTooLong):
        StructuralChangeProposalPost(reason="a" * (room + 1), edits=PROPOSAL.edits)


# %% rendering


def test_a_long_title_is_posted_on_one_line():
    """
    A text longer than a line of YAML usually is stays on its line, so it can be copied
    whole.
    """
    title = "every word of a long title " * 10 + "stays"
    proposal = StructuralChangeProposalPost(
        reason="One edit.", edits=(ItemRescoped(item="a", title=title),)
    )

    assert f"  title: {title}" in proposal.markdown.splitlines()


def test_a_proposal_renders_its_edits_as_a_yaml_code_block():
    """
    A proposal posts its reason, then its edits as the YAML code block a session parses.
    """
    assert (
        PROPOSAL.markdown
        == TextFile(path=StructuralChangeProposalSnippet.POSTED).read()
    )


def test_an_edit_is_posted_with_its_letters_as_written():
    """
    A title with letters beyond ASCII is posted readable, and reads back.
    """
    title = "Prüfe jede Änderung – überall"
    proposal = StructuralChangeProposalPost(
        reason="One edit.", edits=(ItemRescoped(item="proposal-template", title=title),)
    )

    assert title in proposal.markdown
    assert (
        StructuralChangeProposalPost.from_markdown(markdown=proposal.markdown)
        == proposal
    )


@pytest.mark.parametrize(
    "notes",
    ["Run:\n```bash\nls\n```\nand wait.", "One line\u2028and another\x85and a third"],
    ids=["a code block", "line breaks beyond the line feed"],
)
def test_notes_of_several_lines_stay_inside_the_code_block(notes):
    """
    No line of an edit's text opens a line of the post, where a fence would end the code
    block early, and the text reads back as it was.
    """
    proposal = StructuralChangeProposalPost(
        reason="One edit.",
        edits=(ItemRescoped(item="a", title="Names each edit", notes=notes),),
    )

    fences = [
        line.strip()
        for line in proposal.markdown.splitlines()
        if line.strip().startswith(CodeBlockLanguage.fence)
    ]
    assert fences == [CodeBlockLanguage.YAML.opening_fence, CodeBlockLanguage.fence]
    assert (
        StructuralChangeProposalPost.from_markdown(markdown=proposal.markdown)
        == proposal
    )


def test_a_proposal_dumped_as_python_keeps_its_edits_as_data():
    """
    A proposal dumped as Python objects holds its edits as data, not as Markdown.
    """
    dumped = TypeAdapter(StructuralChangeProposalPost).dump_python(PROPOSAL)

    assert dumped["edits"] == TypeAdapter(tuple[AnyPlanEdit, ...]).dump_python(
        PROPOSAL.edits
    )
