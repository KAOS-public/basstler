"""
A structural change to a plan, proposed on its tracking issue as a post naming each edit
it makes to the plan's items.
"""

from __future__ import annotations

import re
from abc import ABC
from typing import Annotated, Any, Literal, Self

from pydantic import (
    AfterValidator,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    StringConstraints,
    model_serializer,
    model_validator,
)

from basstler.class_property import classproperty
from basstler.github.post import GitHubPost, PostSection, SessionFooter, YAMLCodeBlock
from basstler.json_model import ValidatedJSONModel
from basstler.markdown_code_block import CodeFenceMark
from basstler.plan.difficulty import ItemDifficulty
from basstler.plan.exceptions import (
    ProposalIsNotAsRendered,
    ProposalTooLong,
    ReasonIsNotPlainProse,
)
from basstler.plan.work_classification import WorkKind
from basstler.regular_expression import (
    CharacterRange,
    CharacterSet,
    RegularExpression,
)

# %% limits

MAXIMUM_BODY_LENGTH = 65_536
"""
The most characters GitHub takes as the body of a comment.
"""

type FilledText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
"""
A text holding more than blank space.
"""

# %% edits


class PlanEdit(ValidatedJSONModel, ABC, config=ConfigDict(extra="forbid")):
    """
    One change a structural change makes to one item of the plan, its kind named by its
    ``change`` tag; a field left ``None`` is one the edit leaves as it is, and a key the
    edit does not read is refused.
    """

    item: FilledText
    """
    The identifier of the item the edit changes.
    """

    @model_serializer(mode="wrap")
    def write_changed_fields(
        self, serialize: SerializerFunctionWrapHandler
    ) -> dict[str, Any]:
        """
        :param serialize: Writes every field of the edit.
        :return: The fields the edit sets, without those it leaves as they are.
        """
        return {
            key: value for key, value in serialize(self).items() if value is not None
        }


# %% fields several edits set


class HasTitle(PlanEdit, ABC):
    """
    An edit setting the item's title.
    """

    title: FilledText
    """
    What the item does once the edit is applied.
    """


class HasTrack(PlanEdit, ABC):
    """
    An edit setting the item's track.
    """

    track: FilledText
    """
    The identifier of the track the item is on once the edit is applied.
    """


class HasDependencies(PlanEdit, ABC):
    """
    An edit setting every item the item depends on.
    """

    depends_on: tuple[FilledText, ...]
    """
    Every item it depends on once the edit is applied, written as
    :attr:`.ManifestKey.DEPENDS_ON` writes them.
    """


# %% the kinds of edit


class ItemAdded(HasDependencies, HasTrack, HasTitle):
    """
    A new item added to the plan.
    """

    difficulty: ItemDifficulty
    """
    How hard the item is to carry out.
    """

    kind: WorkKind
    """
    What the item does to the code.
    """

    change: Literal["added"] = "added"
    """
    The tag naming the edit.
    """


class ItemRemoved(PlanEdit):
    """
    An item taken out of the plan without landing.
    """

    change: Literal["removed"] = "removed"
    """
    The tag naming the edit.
    """


class ItemMoved(HasTrack):
    """
    An item moved to another track, of this plan or another.
    """

    plan: str | None = None
    """
    The identifier of the plan it moves to; ``None`` when it stays in this plan.
    """

    change: Literal["moved"] = "moved"
    """
    The tag naming the edit.
    """


class ItemRescoped(HasTitle):
    """
    An item whose work is redrawn.
    """

    notes: str | None = None
    """
    The item's new notes; ``None`` keeps the notes it has.
    """

    change: Literal["rescoped"] = "rescoped"
    """
    The tag naming the edit.
    """


class DependenciesRewired(HasDependencies):
    """
    An item made to depend on another set of items.
    """

    change: Literal["dependencies-rewired"] = "dependencies-rewired"
    """
    The tag naming the edit.
    """


type AnyPlanEdit = Annotated[
    ItemAdded | ItemRemoved | ItemMoved | ItemRescoped | DependenciesRewired,
    Field(discriminator="change"),
]
"""
An edit of any kind, read as the kind its ``change`` tag names.
"""

# %% the proposal


class StructuralChangeProposalPost(GitHubPost):
    """
    The comment on a plan's tracking issue proposing a structural change: why, and each
    edit it makes to the plan.
    """

    reason: Annotated[
        str,
        PostSection(label="What changes and why"),
        AfterValidator(lambda text: "\n".join(text.splitlines()).strip()),
        Field(min_length=1),
    ]
    """
    What the change does to the plan and why, in prose.
    """

    edits: Annotated[
        tuple[AnyPlanEdit, ...],
        Field(min_length=1),
        PostSection(label="Plan edits"),
        YAMLCodeBlock(),
    ]
    """
    Each edit to the plan, in the order a session applies them.
    """

    @classproperty
    def more_than_prose(cls) -> re.Pattern[str]:
        """
        What does more in a reason than show its text: HTML, a code fence and a link
        definition can hide text on the page, and a mention notifies an account.

        >>> pattern = StructuralChangeProposalPost.more_than_prose
        >>> pattern.findall("<!-- [a]: # ``` @someone")
        ['<!', ']:', '```', '@s']
        >>> pattern.findall("a < b, [a](https://example.org) `b`")
        []
        """
        return RegularExpression.either(
            RegularExpression.sequence(
                "<", CharacterSet.any_of(CharacterRange.ASCII_LETTER, "/!?")
            ),
            *CodeFenceMark,
            "]:",
            RegularExpression.sequence(
                "@", CharacterSet.any_of(CharacterRange.ASCII_ALPHANUMERIC)
            ),
        ).compiled()

    @model_validator(mode="after")
    def refuse_unreadable(self) -> Self:
        """
        :return: The proposal, unchanged.
        :raises ReasonIsNotPlainProse: If its reason does more than show its text.
        :raises ProposalTooLong: If GitHub would refuse its length.
        """
        headings = {section.heading for section in self.sections.values()}
        found = [
            *self.more_than_prose.findall(self.reason),
            *headings.intersection(self.reason.splitlines()),
        ]
        if found:
            raise ReasonIsNotPlainProse(found=found[0])
        length = len(self.markdown)
        if length > MAXIMUM_BODY_LENGTH:
            raise ProposalTooLong(length=length, maximum_length=MAXIMUM_BODY_LENGTH)
        return self

    @classmethod
    def from_markdown(cls, *, markdown: str) -> Self:
        """
        Extends :meth:`.GitHubPost.from_markdown`, reading only a body that shows what
        is read from it, with or without a :class:`.SessionFooter` below it.

        :raises ProposalIsNotAsRendered: If the body holds anything the proposal read
            from it does not render as, blank lines aside.
        """
        unsigned = SessionFooter.pattern.sub("", markdown)
        proposal = super().from_markdown(markdown=unsigned)
        rendered = proposal.markdown
        if cls.shown_lines(markdown=unsigned) != cls.shown_lines(markdown=rendered):
            raise ProposalIsNotAsRendered(rendered=rendered)
        return proposal

    @staticmethod
    def shown_lines(*, markdown: str) -> list[str]:
        """
        :param markdown: A body posted on GitHub.
        :return: Its lines as GitHub breaks them, without the blank ones and the blank
            space ending each.
        """
        lines = (line.rstrip(" \t\r") for line in markdown.split("\n"))
        return [line for line in lines if line]
