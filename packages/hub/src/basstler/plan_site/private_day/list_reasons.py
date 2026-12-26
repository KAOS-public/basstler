"""
Why the day's list is as it is, in few words and only as its run recorded it.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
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
from basstler.recommender.day_plan import (
    AreaAccount,
    ListingReason,
    ShareShortfallReason,
)
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import AnswerNeed
from basstler.recommender.page_words import WORDS_BY_LEFT_OUT_REASON
from basstler.recommender.private_inputs import PreferenceDirection
from basstler.recommender.wording import (
    BeginningOfText,
    CountedNoun,
    FullSentence,
    SentenceStart,
)
from basstler.recommender.work_order import PlacingReason

SHORTFALL_WORDS: dict[ShareShortfallReason, str] = {
    ShareShortfallReason.DATED_WORK_FIRST: "Work with a near deadline came first.",
    ShareShortfallReason.OTHER_AREA_FIRST: "Other areas came first.",
    ShareShortfallReason.NO_ROOM_LEFT: "No room left today.",
    ShareShortfallReason.AREA_AT_MOST_SHARE: "Too large for this week.",
    ShareShortfallReason.ONLY_IDEAS_LEFT: "Only new ideas are left.",
    ShareShortfallReason.LIST_FULL: "The list was full.",
}
"""
Why an area or a piece of work got no place on the day.
"""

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

    standing_wish: str | None
    """
    Which of them an answer elsewhere gave already, by its identifier.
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

    remarks: tuple[OfferedRemark, ...]
    """
    The fields for what the owner would change, shown one after the other.
    """

    @property
    def answer_groups(self) -> Iterator[tuple[OfferedAnswer, ...]]:
        """
        Its answers, those about one thing together.
        """
        for area in self.areas:
            yield area.wishes
        for remark in self.remarks:
            yield (remark,)

    @property
    def word_count(self) -> int:
        """
        How many words a reader sees, headings and buttons included.
        """
        lines = [*self.areas, *self.listed, *self.left_out]
        texts = [
            "Why these? This week Today Left out What would you change? Save",
            *(f"{line.subject} {line.text}" for line in lines),
            *(wish.label for area in self.areas for wish in area.wishes),
        ]
        return len(" ".join(texts).split())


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

    most_words: int = 90
    """
    How many words a reader sees; left-out work gives way first.
    """

    most_title_words: int = 3
    """
    How many words of a title are shown.
    """

    most_remarks: int = 5
    """
    How many remarks a day takes.
    """

    @property
    def list_reasons(self) -> ListReasons:
        """
        The reasons.
        """
        reasons = ListReasons(
            areas=tuple(self._areas()),
            listed=tuple(self._listed()),
            left_out=tuple(self._left_out()),
            remarks=tuple(
                OfferedRemark(
                    path=PageDocumentPath(
                        collection=PageCollection.REMARKS,
                        identifier=f"{self.facts.day.isoformat()}--{number}",
                    ),
                    label="Save",
                    confirmation="Kept until a session reads it. No rule uses it.",
                    explanation="What would you change?",
                    needs=AnswerNeed.SENTENCE,
                )
                for number in range(1, self.most_remarks + 1)
            ),
        )
        while reasons.word_count > self.most_words and reasons.left_out:
            reasons = replace(reasons, left_out=reasons.left_out[:-1])
        return reasons

    def _areas(self) -> Iterator[AreaReasons]:
        """
        :return: Each area with a share or with a task, and the startup work.
        """
        for area in self.facts.daily_list.account.areas:
            has_share = area.least_points or area.most_points is not None
            is_startup = area.focus_area_name == STARTUP_AREA_NAME
            if not (has_share or area.listed_count or is_startup):
                continue
            word = self.facts.areas.word_of(area_name=area.focus_area_name)
            wishes = {
                direction: self._wish(area=area, word=word, direction=direction)
                for direction in PreferenceDirection
            }
            yield AreaReasons(
                subject=f"{SentenceStart(words=word).text}.",
                text=" ".join(self._sentences_about(area=area)),
                wishes=tuple(wishes.values()),
                standing_wish=next(
                    (
                        wishes[preference.direction].identifier
                        for preference in self.facts.knowledge.preferences_on(
                            day=self.facts.day
                        )
                        if area.focus_area_name in preference.focus_area_names
                        and preference.page_answer != self._wish_path(area=area)
                    ),
                    None,
                ),
            )

    def _sentences_about(self, *, area: AreaAccount) -> Iterator[str]:
        """
        :param area: What an area has.
        :return: Its share and what was done for it, how many tasks it has or why none,
            then for the startup work the issues that go before everything.
        """
        counted = f"{area.counted_points:g} counted."
        if area.least_points:
            yield f"At least {area.least_points:g} points, {counted}"
        elif area.most_points is not None:
            yield f"At most {area.most_points:g} points, {counted}"
        else:
            yield counted
        if area.listed_count:
            yield f"{CountedNoun(count=area.listed_count, singular='task').text}."
        elif area.shortfall_reason is not None:
            yield SHORTFALL_WORDS[area.shortfall_reason]
        else:
            yield "Nothing useful is ready."
        issue_count = self.facts.daily_list.account.priority_issue_count
        if area.focus_area_name == STARTUP_AREA_NAME and issue_count is not None:
            yield f"Issues waiting for you go first: {issue_count} open."

    @staticmethod
    def _wish_path(*, area: AreaAccount) -> PageDocumentPath:
        """
        :param area: What an area has.
        :return: The document of what the owner wants of it, which holds one direction.
        """
        return PageDocumentPath.of_name(
            collection=PageCollection.PREFERENCES, name=f"area/{area.focus_area_name}"
        )

    def _wish(
        self, *, area: AreaAccount, word: str, direction: PreferenceDirection
    ) -> OfferedWish:
        """
        :param area: What an area has.
        :param word: What the page calls it.
        :param direction: Whether more or less of it is wanted.
        :return: The button saying so, with what it does.
        """
        is_moved = area.shortfall_reason is not None or any(
            entry.focus_area_name == area.focus_area_name
            and entry.listed_because is not ListingReason.PRIORITY_ISSUE
            for entry in self.facts.daily_list.entries
        )
        outcome = (
            "Each Refresh uses it. Your weekly shares stay."
            if is_moved
            else "It moves no task yet: nothing useful is ready here."
        )
        return OfferedWish(
            path=self._wish_path(area=area),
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
        :return: Why the list took it, and the goal whose next step it is.
        """
        word = self.facts.areas.word_of(area_name=entry.focus_area_name)
        text = self._sentence(words=entry.listed_because.replace("its area", word))
        if entry.placed_because is not PlacingReason.NEXT_STEP or entry.goal is None:
            return text
        goal_name, *_ = entry.goal.title.split(":")
        return f"{text} {self._sentence(words=f'{self._short(words=goal_name)} first')}"

    def _left_out(self) -> Iterator[ReasonLine]:
        """
        :return: Why each piece named by the run is not listed.
        """
        for piece in self.facts.daily_list.account.left_out:
            task = self.facts.task_of(work=piece.work)
            title = self.task_maker.task_from(task=task).title
            yield ReasonLine(
                subject=f"{self._short(words=title)}:",
                text=(
                    SHORTFALL_WORDS[piece.reason]
                    if isinstance(piece.reason, ShareShortfallReason)
                    else self._sentence(words=WORDS_BY_LEFT_OUT_REASON[piece.reason])
                ),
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
