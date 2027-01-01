"""
Why the day's list is as it is, in few words and only as its run recorded it.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import groupby

from basstler.json_model import ValidatedJSONModel
from basstler.plan_site.daily_list import DailyListEntry
from basstler.plan_site.daily_page.facts import PageFacts
from basstler.plan_site.private_day.offered_answers import (
    OfferedAnswer,
    OfferedRemark,
    OfferedWish,
)
from basstler.plan_site.private_day.private_task import PrivateTaskMaker
from basstler.recommender.area_scope import STARTUP_AREA_NAME
from basstler.recommender.day_plan import AreaAccount, ListingReason
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import AnswerNeed
from basstler.recommender.private_inputs import PreferenceDirection
from basstler.recommender.wording import (
    BeginningOfText,
    CountedNoun,
    FullSentence,
    SentenceStart,
)
from basstler.recommender.work_order import PlacingReason

# %% what the page shows


class ReasonLine(ValidatedJSONModel):
    """
    One line saying why.
    """

    subject: str
    """
    What it is about.
    """

    text: str
    """
    The reason.
    """


class AreaReasons(ReasonLine):
    """
    What one area has of its week and of the day.
    """

    wishes: tuple[OfferedWish, ...]
    """
    The buttons for more and for less of it.
    """


class ListReasons(ValidatedJSONModel):
    """
    Why the day's list is as it is.
    """

    areas: tuple[AreaReasons, ...]
    """
    The areas.
    """

    listed: tuple[ReasonLine, ...]
    """
    Why the tasks are listed, by their places.
    """

    left_out: tuple[ReasonLine, ...]
    """
    Why some work is not.
    """

    remark: OfferedRemark
    """
    The field for what the owner would change.
    """

    @property
    def answer_groups(self) -> Iterator[tuple[OfferedAnswer, ...]]:
        """
        The answers about each area.
        """
        for area in self.areas:
            yield area.wishes


# %% making it


@dataclass(frozen=True, kw_only=True)
class ListReasonsMaker:
    """
    Says in few words what a run recorded about its list.
    """

    facts: PageFacts
    """
    What the morning knows.
    """

    task_maker: PrivateTaskMaker
    """
    What names each task in few words.
    """

    most_title_words: int = 3
    """
    How many words of a title are shown.
    """

    @property
    def list_reasons(self) -> ListReasons:
        """
        The reasons.
        """
        return ListReasons(
            areas=tuple(self._areas()),
            listed=tuple(self._listed()),
            left_out=tuple(self._left_out()),
            remark=OfferedRemark(
                path=PageDocumentPath(
                    collection=PageCollection.REMARKS,
                    identifier=f"{self.facts.day.isoformat()}--1",
                ),
                label="Save",
                confirmation="Kept for you to read. No rule uses it.",
                explanation="What would you change?",
                needs=AnswerNeed.SENTENCE,
            ),
        )

    def _areas(self) -> Iterator[AreaReasons]:
        """
        :return: Each area with a share, and the startup work.
        """
        for area in self.facts.daily_list.account.areas:
            has_share = area.least_points or area.most_points is not None
            if area.focus_area_name != STARTUP_AREA_NAME and not has_share:
                continue
            word = self.facts.areas.word_of(area_name=area.focus_area_name)
            yield AreaReasons(
                subject=f"{SentenceStart(words=word).text}.",
                text=" ".join(self._sentences_about(area=area)),
                wishes=tuple(
                    self._wish(area=area, word=word, direction=direction)
                    for direction in PreferenceDirection
                ),
            )

    def _sentences_about(self, *, area: AreaAccount) -> Iterator[str]:
        """
        :param area: What an area has.
        :return: Its share and what was done for it, how many tasks it has or why none,
            then for the startup work the issues that go before everything.
        """
        share = ""
        if area.least_points:
            share = f" of at least {area.least_points:g}"
        elif area.most_points is not None:
            share = f" of at most {area.most_points:g}"
        yield f"{area.counted_points:g}{share} points."
        if area.listed_count:
            yield f"{CountedNoun(count=area.listed_count, singular='task').text}."
        else:
            yield self._why_none(area=area)
        account = self.facts.daily_list.account
        issue_count = account.priority_issue_count
        if area.focus_area_name != STARTUP_AREA_NAME or issue_count is None:
            return
        yield f"Issues listed first: {issue_count}."
        if account.unread_repository_count:
            yield f"Repositories not read: {account.unread_repository_count}."

    def _why_none(self, *, area: AreaAccount) -> str:
        """
        :param area: What an area has.
        :return: Why it has no more tasks.
        """
        return self._sentence(
            words=area.shortfall_reason or "nothing known to help is ready"
        )

    def _wish(
        self, *, area: AreaAccount, word: str, direction: PreferenceDirection
    ) -> OfferedWish:
        """
        :param area: What an area has.
        :param word: What the page calls it.
        :param direction: Whether more or less of it is wanted.
        :return: The button saying so, with what it does; both of an area share a
            document, which holds one direction.
        """
        reason = area.shortfall_reason
        has_movable_task = any(
            entry.focus_area_name == area.focus_area_name
            and entry.listed_because is not ListingReason.PRIORITY_ISSUE
            for entry in self.facts.daily_list.entries
        )
        outcome = "Each Refresh uses it. Your weekly shares stay."
        if not has_movable_task and (reason is None or reason.holds_in_every_order):
            outcome = f"It moves no task yet. {self._why_none(area=area)}"
        return OfferedWish(
            path=PageDocumentPath.of_name(
                collection=PageCollection.PREFERENCES,
                name=f"area/{area.focus_area_name}",
            ),
            label=SentenceStart(words=direction).text,
            confirmation=f"Kept: {direction} {word}. {outcome}",
            direction=direction,
            area_name=area.focus_area_name,
        )

    def _listed(self) -> Iterator[ReasonLine]:
        """
        :return: Why the list took its tasks, those after each other with one reason
            together.
        """
        texts = [
            (entry.order, self._text_of(entry=entry))
            for entry in self.facts.daily_list.entries
        ]
        for text, group in groupby(texts, key=lambda numbered: numbered[1]):
            first, *others = [order for order, _ in group]
            places = f"{first} to {others[-1]}" if others else f"{first}"
            yield ReasonLine(subject=f"{places}.", text=text)

    def _text_of(self, *, entry: DailyListEntry) -> str:
        """
        :param entry: An entry of the list.
        :return: Why the list took it, the goal whose next step it is, and whether only
            its plan was judged.
        """
        word = self.facts.areas.word_of(area_name=entry.focus_area_name)
        reasons = [entry.listed_because.replace("its area", word)]
        if (
            entry.placed_because is PlacingReason.NEXT_STEP
            and entry.listed_because is not ListingReason.NEXT_GOAL
            and entry.goal is not None
        ):
            reasons.append(f"{self._short(words=entry.goal.name)} first")
        if entry.is_judged_by_plan:
            reasons.append("judged by its plan")
        return " ".join(self._sentence(words=reason) for reason in reasons)

    def _left_out(self) -> Iterator[ReasonLine]:
        """
        :return: Why each piece named by the run is not listed.
        """
        for piece in self.facts.daily_list.account.left_out:
            task = self.facts.task_of(work=piece.work)
            title = self.task_maker.task_from(task=task).title
            yield ReasonLine(
                subject=f"{self._short(words=title)}:",
                text=self._sentence(words=piece.reason),
            )

    @staticmethod
    def _sentence(*, words: str) -> str:
        """
        :param words: Some words.
        :return: They as a sentence.
        """
        return SentenceStart(words=FullSentence(words=words).text).text

    def _short(self, *, words: str) -> str:
        """
        :param words: What something is called.
        :return: As much of it as is shown.
        """
        return BeginningOfText(words=words, most_words=self.most_title_words).text
