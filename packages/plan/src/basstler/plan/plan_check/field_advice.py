"""
What a save says of new sentences that a field would let a program act on.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime

from basstler.plan.model import ManifestKey, PlanItem, PlanManifest
from basstler.plan.plan_check.dates import WrittenDate
from basstler.plan.plan_check.pull_request_mentions import (
    HoldingWord,
    PullRequestMention,
)
from basstler.plan.plan_check.written_plans import DatedText

# %% one sentence


@dataclass(frozen=True, kw_only=True)
class FieldAdvice:
    """
    A sentence of an item, and the field that says the same to a program.
    """

    item_identifier: str
    """
    The item's id.
    """

    sentence: str
    """
    The sentence.
    """

    manifest_key: ManifestKey
    """
    The field.
    """

    @property
    def text(self) -> str:
        """
        How a person is told it.
        """
        return (
            f'{self.item_identifier} says "{self.sentence}": in its field '
            f"`{self.manifest_key.key}` a program ends or asks about it by itself"
        )


# %% finding them


@dataclass(frozen=True, kw_only=True)
class FieldAdvisor:
    """
    Names the field for each sentence a session added to a plan.
    """

    read: PlanManifest
    """
    The plan as the session read it.
    """

    written: PlanManifest
    """
    The plan as it wrote it.
    """

    moment: datetime
    """
    When it is saved.
    """

    @property
    def advice(self) -> tuple[FieldAdvice, ...]:
        """
        One for each new sentence whose item does not have the field.
        """
        known = {
            sentence
            for item in self.read.items
            for text in self.texts_of(item=item)
            for sentence in text.sentences
        }
        return tuple(
            FieldAdvice(
                item_identifier=item.identifier, sentence=sentence, manifest_key=key
            )
            for item in self.written.items
            for text in self.texts_of(item=item)
            for sentence in text.sentences
            if sentence not in known
            for key in self.fields_for(sentence=sentence, is_blocker=text.is_blocker)
            if not item.content.get(key.key)
        )

    def texts_of(self, *, item: PlanItem) -> Iterator[DatedText]:
        """
        :param item: An item.
        :return: Its notes and what it says blocks it, as if written now.
        """
        for text in (item.notes or "", *item.blockers):
            yield DatedText(
                text=" ".join(text.split()),
                written_at=self.moment,
                is_blocker=text in item.blockers,
            )

    def fields_for(self, *, sentence: str, is_blocker: bool) -> Iterator[ManifestKey]:
        """
        :param sentence: A sentence of an item.
        :param is_blocker: Whether it says what blocks the item.
        :return: The fields that may hold what it says.
        """
        opening = sentence.lower()
        if opening.startswith((HoldingWord.FOLDED, HoldingWord.ABSORBED)):
            yield ManifestKey.FOLDED_INTO
        elif (is_blocker or HoldingWord.is_in(text=sentence)) and any(
            PullRequestMention.all_in(text=sentence)
        ):
            yield ManifestKey.WAITS_FOR
        dates = WrittenDate.all_in(
            text=DatedText(text=sentence, written_at=self.moment)
        )
        if any(written.day > self.moment.date() for written in dates):
            yield ManifestKey.DUE
