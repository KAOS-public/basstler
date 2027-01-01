"""
The documents of the owner's page that ask what only they know: at most two questions a
day, one of them once a week about begun work.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from math import ceil
from datetime import date, timedelta
from functools import cached_property
from typing import Any

from basstler.class_property import classproperty
from basstler.plan_site.daily_list import ListedQuestion
from basstler.plan_site.daily_page.facts import PageSection
from basstler.plan_site.daily_page.work_links import WorkLinks
from basstler.recommender.absence import AbsenceReason
from basstler.recommender.assessed_task import AssessedTask
from basstler.recommender.goal_outlook import AreaPace
from basstler.recommender.goals import WorkResult
from basstler.recommender.new_ideas import BENEFICIARY_WORDS
from basstler.recommender.page_answers import (
    DecisionOption,
    EndingOption,
    FinishedOption,
    GoalCannotBeMetOption,
    GoalPassedOption,
    QuestionKind,
    RealDateOption,
    StillWantedOption,
    WaitsForOption,
)
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import (
    AnswerNeed,
    QuestionAnswerDocument,
    QuestionDocument,
    QuestionOption,
    QuestionProof,
)
from basstler.recommender.page_words import PLAIN_SIZES
from basstler.recommender.private_inputs import BenefitSize
from basstler.recommender.shown_days import RestRule
from basstler.recommender.wording import PlainDay
from basstler.recommender.work_reference import WorkReference, WorkReferenceText
from basstler.recommender.work_task import TaskKind

RESULT_BY_TASK_KIND: dict[TaskKind, WorkResult] = {
    TaskKind.DECIDE: WorkResult.INSIGHT,
    TaskKind.READ: WorkResult.INSIGHT,
    TaskKind.WRITE: WorkResult.PAPER,
    TaskKind.REVIEW: WorkResult.TOOL,
    TaskKind.EXPERIMENT: WorkResult.EXPERIMENT,
    TaskKind.BUILD: WorkResult.TOOL,
    TaskKind.ANSWER: WorkResult.INSIGHT,
}
"""
What each kind of task leaves behind once it is finished.
"""

# %% what a question is about


@dataclass(frozen=True, kw_only=True)
class QuestionSubject:
    """
    What makes two questions of different days the same one.
    """

    kind: QuestionKind | str
    """
    What it settles.
    """

    name: str
    """
    The goal or the work it is about, one spelling for each.
    """

    about_day: date | None
    """
    The day it is about, ``None`` for a question about none.
    """

    @classmethod
    def of_listed(cls, *, question: ListedQuestion) -> QuestionSubject:
        """
        :param question: A question the day's list raises.
        :return: Its subject; the last day of a goal belongs to the goal and is none.
        """
        return cls(
            kind=question.kind,
            name=cls._name_of(
                work=question.work,
                goal=question.goal_identifier or question.preference_identifier,
            ),
            about_day=question.day if question.kind.is_about_day else None,
        )

    @classmethod
    def of_document(cls, *, document: QuestionDocument) -> QuestionSubject:
        """
        :param document: A question of the page.
        :return: Its subject.
        """
        return cls(
            kind=document.kind,
            name=cls._name_of(
                work=document.work, goal=document.goal or document.preference
            ),
            about_day=document.about_day,
        )

    @staticmethod
    def _name_of(*, work: WorkReference | None, goal: str | None) -> str:
        """
        :param work: The work asked about, ``None`` for none.
        :param goal: The goal or the preference asked about, ``None`` for none.
        :return: The name of the one there is, empty without either.
        """
        if work is None:
            return goal or ""
        return WorkReferenceText().caseless_name_of(reference=work)

    @property
    def text(self) -> str:
        """
        It as one name, the same on every day.
        """
        parts = (self.kind, self.name, self.about_day)
        return "--".join(str(part) for part in parts if part is not None)

    def path_on(self, *, day: date) -> PageDocumentPath:
        """
        :param day: The day it is first asked.
        :return: The document asking it.
        """
        return PageDocumentPath.of_name(
            collection=PageCollection.QUESTIONS, name=f"{self.text}--{day}"
        )


# %% the questions on the page


@dataclass(frozen=True, kw_only=True)
class AskedQuestion:
    """
    A question the page has.
    """

    path: PageDocumentPath
    """
    Its document.
    """

    document: QuestionDocument
    """
    What it holds.
    """

    answered_on: date | None = None
    """
    The day of the answer that holds, ``None`` while it is open.
    """

    need_left: AnswerNeed | None = None
    """
    What that answer lacks, ``None`` for nothing.
    """

    @property
    def is_settled(self) -> bool:
        """
        Whether it was answered and nothing is missing that it has to be asked again
        for; what stopped work taught has a question of its own.

        That the right work was found settles nothing where the two then wait for each
        other.
        """
        if self.answered_on is None:
            return False
        condition = self.document.returns_after
        if condition is not None and not condition.is_told_by_owner:
            return False
        is_asked_apart = (
            self.need_left is AnswerNeed.SENTENCE
            and self.document.work is not None
            and self.document.kind
            not in (QuestionKind.WHAT_LEARNED, QuestionKind.WAITS_FOR)
        )
        return self.need_left is None or is_asked_apart

    @property
    def asked_on(self) -> date:
        """
        The day it was first asked.
        """
        return self.document.asked_on or self.document.day

    @property
    def subject(self) -> QuestionSubject:
        """
        What it is about.
        """
        return QuestionSubject.of_document(document=self.document)


@dataclass(frozen=True, kw_only=True)
class QuestionsSection(PageSection):
    """
    The day's questions, and every question answered so far.
    """

    most_a_day: int = 2
    """
    The most questions of one day, those answered on it included.
    """

    days_between_endings: int = 7
    """
    How long after a question about how begun work ends the next is asked.
    """

    days_until_asked_again: int = 28
    """
    How long after an answer the same thing is not asked again, although it still is not
    settled.
    """

    kinds: frozenset[str] | None = None
    """
    What the questions may settle, ``None`` for everything.
    """

    @classproperty
    def collection(cls) -> PageCollection:
        return PageCollection.QUESTIONS

    # %% what the page has

    @cached_property
    def _asked(self) -> tuple[AskedQuestion, ...]:
        """
        Every question of the page.
        """
        answer_by_name = {
            path.identifier: answer
            for path, answer in self.facts.documents_in(
                collection=PageCollection.QUESTION_ANSWERS, kind=QuestionAnswerDocument
            ).items()
            if not answer.undone
        }
        return tuple(
            self._asked_of(
                path=path,
                document=document,
                answer=answer_by_name.get(path.identifier),
            )
            for path, document in self.facts.documents_in(
                collection=self.collection, kind=QuestionDocument
            ).items()
            if self._is_asked_here(kind=document.kind)
        )

    def _is_asked_here(self, *, kind: str) -> bool:
        """
        :param kind: What a question settles.
        :return: Whether it belongs among these.
        """
        return self.kinds is None or kind in self.kinds

    def _asked_of(
        self,
        *,
        path: PageDocumentPath,
        document: QuestionDocument,
        answer: QuestionAnswerDocument | None,
    ) -> AskedQuestion:
        """
        :param path: A question's document.
        :param document: What it holds.
        :param answer: The answer that holds, ``None`` without one.
        :return: The question with what is left of it.
        """
        if answer is None:
            return AskedQuestion(path=path, document=document)
        answered_on = self.facts.day_of(moment=answer.last_change)
        return AskedQuestion(
            path=path,
            document=document,
            answered_on=answered_on,
            need_left=document.need_left_by(answer=answer, answered_on=answered_on),
        )

    def kept_documents(self) -> dict[PageDocumentPath, dict[str, Any]]:
        """
        :meth:`PageSection.kept_documents`: every answered question, without which its
        answer could not be read again, and those asked lately.
        """
        contents = self.facts.exported_in(collection=self.collection)
        yesterday = self.facts.day - timedelta(days=1)
        kept = {}
        for asked in self._asked:
            is_of_today = asked.document.day == self.facts.day
            if asked.answered_on is not None:
                kept[asked.path] = contents[asked.path]
            elif is_of_today:
                kept[asked.path] = replace(asked.document, day=yesterday).to_json()
            elif self._is_kept_since(last_day=asked.document.day):
                kept[asked.path] = contents[asked.path]
        return kept

    # %% the day's questions

    def made_documents(self) -> Iterator[tuple[PageDocumentPath, QuestionDocument]]:
        orders_taken = {
            asked.document.order
            for asked in self._asked
            if asked.answered_on is not None and asked.document.day == self.facts.day
        }
        orders_free = [
            order
            for order in range(1, self.most_a_day + 1)
            if order not in orders_taken
        ][: max(0, self.most_a_day - len(orders_taken))]
        questions = (*self._ending_questions(), *self._other_questions())
        for order, (path, document) in zip(orders_free, questions, strict=False):
            yield path, replace(document, order=order)

    def _ending_questions(self) -> Iterator[tuple[PageDocumentPath, QuestionDocument]]:
        """
        :return: The week's question about begun work, none once it was settled; one
            whose answer lacks something is asked again the day after.
        """
        first_day = self.facts.day - timedelta(days=self.days_between_endings - 1)
        of_the_week = [
            asked
            for asked in self._asked
            if asked.document.kind is QuestionKind.FINISH_OR_CLOSE
            and asked.asked_on >= first_day
        ]
        if any(asked.is_settled for asked in of_the_week):
            return
        waiting = [
            asked
            for asked in of_the_week
            if (task := self._task_of(work=asked.document.work)) is not None
            and not task.is_never_listed
        ]
        waiting.sort(key=lambda asked: (asked.answered_on is not None, asked.path.text))
        for asked in waiting:
            if asked.answered_on != self.facts.day and not self._rests(
                subject=asked.subject
            ):
                yield self._asked_today(asked=asked)
            return
        for question in self._raised:
            task = self._task_of(work=question.work)
            if question.kind is QuestionKind.FINISH_OR_CLOSE and task is not None:
                path = QuestionSubject.of_listed(question=question).path_on(
                    day=self.facts.day
                )
                yield path, self._ending_document_of(question=question, task=task)

    def _asked_today(
        self, *, asked: AskedQuestion
    ) -> tuple[PageDocumentPath, QuestionDocument]:
        """
        :param asked: A question that waits for an answer or for the rest of it.
        :return: It among the day's; once answered it is a new document, so that the
            answer it has stays with it.
        """
        document = replace(asked.document, day=self.facts.day)
        if asked.answered_on is None:
            return asked.path, document
        return (
            asked.subject.path_on(day=self.facts.day),
            replace(document, asked_on=self.facts.day),
        )

    def _other_questions(self) -> Iterator[tuple[PageDocumentPath, QuestionDocument]]:
        """
        :return: Every other question that waits for an answer: whether work is finished
            that would else be listed or was asked about before, what work put off waits
            for, then those the page has already.
        """
        open_by_subject = {
            asked.subject: asked for asked in self._asked if asked.answered_on is None
        }
        raised = [
            (QuestionSubject.of_listed(question=question), question)
            for question in self._raised
            if question.kind is not QuestionKind.FINISH_OR_CLOSE
        ]
        raised.sort(
            key=lambda pair: (
                not (
                    pair[1].holds_off_entry
                    or (
                        pair[1].kind is QuestionKind.FINISHED
                        and pair[0] in open_by_subject
                    )
                ),
                pair[1].kind is not QuestionKind.WAITS_FOR,
                pair[0] not in open_by_subject,
            )
        )
        for subject, question in raised:
            asked = open_by_subject.get(subject)
            asked_on = self.facts.day if asked is None else asked.asked_on
            yield (
                subject.path_on(day=asked_on) if asked is None else asked.path,
                replace(self._document_of(question=question), asked_on=asked_on),
            )

    @property
    def _raised(self) -> tuple[ListedQuestion, ...]:
        """
        What the day's list raises, the owner neither answered today nor settled lately
        and does not rest.
        """
        first_day = self.facts.day - timedelta(days=self.days_until_asked_again)
        answered = {
            asked.subject
            for asked in self._asked
            if asked.answered_on == self.facts.day
            or (asked.is_settled and asked.answered_on > first_day)
        }
        return tuple(
            question
            for question in self.facts.daily_list.questions
            if self._is_asked_here(kind=question.kind)
            and (subject := QuestionSubject.of_listed(question=question))
            not in answered
            and not self._rests(subject=subject)
        )

    def _rests(self, *, subject: QuestionSubject) -> bool:
        """
        :param subject: What a question is about.
        :return: Whether it was asked on so many days without an answer that it rests.
        """
        rest = RestRule().last_rest(
            shown_on=self.facts.knowledge.shown.days_of_question(
                name=subject.text, before=self.facts.day
            ),
            last_sign=max(
                (
                    asked.answered_on
                    for asked in self._asked
                    if asked.answered_on is not None and asked.subject == subject
                ),
                default=None,
            ),
        )
        return rest is not None and rest.holds_on(day=self.facts.day)

    @property
    def asked_names(self) -> tuple[str, ...]:
        """
        The name of each question the page asks on the day.
        """
        return tuple(
            QuestionSubject.of_document(document=document).text
            for _, document in self.made_documents()
        )

    def _task_of(self, *, work: WorkReference | None) -> AssessedTask | None:
        """
        :param work: The work a question is about, ``None`` for none.
        :return: What is known of it, ``None`` when nobody can take it up.
        """
        return None if work is None else self.facts.task_of(work=work)

    # %% the words of each

    def _document_of(self, *, question: ListedQuestion) -> QuestionDocument:
        """
        :param question: A question about a goal, an end or a day.
        :return: It as the page shows it.
        """
        match question.kind:
            case QuestionKind.DECISION:
                return self._decision_document_of(question=question)
            case QuestionKind.REAL_DATE:
                return self._real_date_document_of(question=question)
            case QuestionKind.GOAL_PASSED:
                return self._passed_document_of(question=question)
            case QuestionKind.GOAL_CANNOT_BE_MET:
                return self._out_of_reach_document_of(question=question)
            case QuestionKind.WHAT_LEARNED:
                return self._stopped_document_of(question=question)
            case QuestionKind.WAITS_FOR:
                return self._waiting_document_of(question=question)
            case QuestionKind.STILL_WANTED:
                return self._still_wanted_document_of(question=question)
        return self._blank_document_of(
            question=question,
            text="Your plan still calls this open. Is it finished?",
            why="A finished piece of work leaves every list.",
            options=(
                QuestionOption(
                    key=FinishedOption.YES,
                    text="Yes, it is finished",
                    recommended=question.is_landing_proven,
                ),
                QuestionOption(key=FinishedOption.PARTLY, text="Only a part of it"),
                QuestionOption(key=FinishedOption.NO, text="No"),
            ),
        )

    def _stopped_document_of(self, *, question: ListedQuestion) -> QuestionDocument:
        """
        :param question: What stopped work taught, which the owner did not write.
        :return: It as the page shows it.
        """
        document = self._blank_document_of(
            question=question,
            text="You stopped it. What did you learn?",
            why="It stays off the list either way. Without your sentence it does not "
            "count as brought to an end.",
            options=(
                QuestionOption(
                    key=EndingOption.CLOSE,
                    text="I write what I learned",
                    needs=AnswerNeed.SENTENCE,
                ),
                QuestionOption(
                    key=EndingOption.LATER,
                    text="I go on after all: put it back among the ideas",
                ),
            ),
        )
        return self._about_wanted_result(question=question, document=document)

    def _still_wanted_document_of(
        self, *, question: ListedQuestion
    ) -> QuestionDocument:
        """
        :param question: Whether a preference without an end still holds.
        :return: It as the page shows it.
        """
        return self._blank_document_of(
            question=question,
            text="Do you still want this?",
            why="It moves work up or down every day until you end it.",
            options=(
                QuestionOption(
                    key=StillWantedOption.KEEP, text="Yes, until I change it"
                ),
                QuestionOption(key=StillWantedOption.DROP, text="No, end it"),
            ),
        )

    def _waiting_document_of(self, *, question: ListedQuestion) -> QuestionDocument:
        """
        :param question: What work put off waits for.
        :return: It as the page shows it, the work proposed as its first link; what the
            owner wrote stands in the text and is no proof.
        """
        condition = question.returns_after
        awaited = None if condition is None else condition.work
        known = WorkLinks(facts=self.facts)
        links = () if awaited is None else known.links_of(work=awaited)
        written = (
            f"You put it off until this is done: \u201c{question.proof_text}\u201d."
        )
        other_options = (
            QuestionOption(
                key=WaitsForOption.ANOTHER,
                text="I mean other work",
                needs=AnswerNeed.SENTENCE,
            ),
            QuestionOption(
                key=WaitsForOption.DAY,
                text="Bring it back on a day",
                needs=AnswerNeed.DAY,
            ),
        )
        asked = replace(question, proof_text=None)
        if condition is None or condition.is_told_by_owner:
            document = self._blank_document_of(
                question=asked,
                text=(
                    f"{written} No open work I know fits. Is it done now?"
                    if awaited is None
                    else f"It and \u201c{known.title_of(work=awaited)}\u201d wait "
                    "for each other. Bring this one back?"
                ),
                why="It stays off the list until you say so.",
                options=(
                    QuestionOption(key=WaitsForOption.YES, text="Yes, bring it back"),
                    QuestionOption(key=WaitsForOption.LATER, text="Not yet"),
                    *other_options,
                ),
            )
            return replace(
                document, returns_after=condition, links=(*links, *document.links)
            )
        document = self._blank_document_of(
            question=asked,
            text=f"{written} I think you mean the work linked first below. Right?",
            why="It stays off the list until that is over, and that work can come on it.",
            options=(
                QuestionOption(key=WaitsForOption.YES, text="Yes", recommended=True),
                *other_options,
            ),
        )
        return replace(
            document, returns_after=condition, links=(*links, *document.links)
        )

    def _decision_document_of(self, *, question: ListedQuestion) -> QuestionDocument:
        """
        :param question: Whether the owner goes after a goal.
        :return: It as the page shows it.
        """
        last_day = self._day_text(day=question.day)
        return self._blank_document_of(
            question=question,
            text=f"Do you go after it? Its last day is {last_day}.",
            why="Its work stays off every list until you decide.",
            options=(
                QuestionOption(key=DecisionOption.YES, text="Yes"),
                QuestionOption(key=DecisionOption.NO, text="No, drop it"),
                QuestionOption(key=DecisionOption.LATER, text="Ask me in four weeks"),
            ),
        )

    def _real_date_document_of(self, *, question: ListedQuestion) -> QuestionDocument:
        """
        :param question: Whether a day a plan names is real.
        :return: It as the page shows it.
        """
        named_day = self._day_text(day=question.day)
        document = self._blank_document_of(
            question=question,
            text=f"The plan names {named_day}: is that a real date?",
            why="A real date moves the work up as it comes near. Until you answer, it "
            "changes nothing.",
            options=(
                QuestionOption(
                    key=RealDateOption.YES, text="Yes, it has to be ready by then"
                ),
                QuestionOption(key=RealDateOption.NO, text="No"),
            ),
        )
        return replace(document, about_day=question.day)

    def _passed_document_of(self, *, question: ListedQuestion) -> QuestionDocument:
        """
        :param question: What becomes of something aimed at whose last day passed.
        :return: It as the page shows it.
        """
        last_day = self._day_text(day=question.day)
        document = self._blank_document_of(
            question=question,
            text=f"Its last day was {last_day}. What becomes of it?",
            why="Until you answer, its work is not put first any more.",
            options=(
                QuestionOption(
                    key=GoalPassedOption.NEW_DAY,
                    text="It gets a new day",
                    needs=AnswerNeed.DAY,
                ),
                QuestionOption(
                    key=GoalPassedOption.ENDED,
                    text="It is over: I write what came out",
                    needs=AnswerNeed.SENTENCE,
                ),
                QuestionOption(
                    key=GoalPassedOption.DROPPED,
                    text="Drop it: I write why",
                    needs=AnswerNeed.SENTENCE,
                ),
            ),
        )
        return self._about_wanted_result(question=question, document=document)

    def _out_of_reach_document_of(
        self, *, question: ListedQuestion
    ) -> QuestionDocument:
        """
        :param question: What gives way of something aimed at that takes longer than its
            time.
        :return: It as the page shows it.
        """
        last_day = self._day_text(day=question.day)
        document = self._blank_document_of(
            question=question,
            text=(
                f"At your pace its work is not finished by {last_day}. What gives way?"
            ),
            why="Until you answer, what can still be ready in time comes first.",
            options=(
                QuestionOption(
                    key=GoalCannotBeMetOption.LEAVE_OUT,
                    text=(
                        "Some of its work: I write what to leave out"
                        if question.work is None
                        else "The work: I stop, and write what I learned"
                    ),
                    needs=AnswerNeed.SENTENCE,
                ),
                QuestionOption(
                    key=GoalCannotBeMetOption.OTHER_DAY,
                    text="The day: I choose another",
                    needs=AnswerNeed.DAY,
                ),
            ),
        )
        return self._about_wanted_result(question=question, document=document)

    def _about_wanted_result(
        self, *, question: ListedQuestion, document: QuestionDocument
    ) -> QuestionDocument:
        """
        :param question: A question about something aimed at.
        :param document: The same as the page shows it.
        :return: It with its last day, and what one piece of work was to leave behind.
        """
        wanted = (
            None
            if question.work is None
            else self.facts.knowledge.commitments.by_work_name.get(
                WorkReferenceText().caseless_name_of(reference=question.work)
            )
        )
        return replace(
            document,
            about_day=question.day,
            result=None if wanted is None else wanted.result,
        )

    def _ending_document_of(
        self, *, question: ListedQuestion, task: AssessedTask
    ) -> QuestionDocument:
        """
        :param question: How begun work ends.
        :param task: What is known of the work.
        :return: It as the page shows it.
        """
        proposed_day = self._day_to_finish(task=task)
        is_put_off = task.absence_reason is AbsenceReason.ASKED_ABOUT
        beginning = (
            "You put it off again and again."
            if is_put_off
            else "You began it, and it is not finished."
        )
        document = self._blank_document_of(
            question=question,
            text=f"{beginning} How does it end?",
            why="With the first answer you can choose another day; the second needs a "
            "sentence on what you learned.",
            options=(
                QuestionOption(
                    key=EndingOption.FINISH,
                    text=f"Finish it by {self._day_text(day=proposed_day)}: "
                    f"{self._gain_of(task=task)}",
                    needs=AnswerNeed.DAY,
                ),
                QuestionOption(
                    key=EndingOption.CLOSE,
                    text="Stop, and write what I learned",
                    needs=AnswerNeed.SENTENCE,
                ),
                QuestionOption(
                    key=EndingOption.LATER, text="Put it back among the ideas"
                ),
            ),
        )
        return replace(
            document,
            result=RESULT_BY_TASK_KIND[task.task_kind],
            proposed_day=proposed_day,
        )

    def _blank_document_of(
        self,
        *,
        question: ListedQuestion,
        text: str,
        why: str,
        options: tuple[QuestionOption, ...],
    ) -> QuestionDocument:
        """
        :param question: A question.
        :param text: What is asked.
        :param why: What the answer changes.
        :param options: The answers offered.
        :return: The question as first asked today, in no place yet.
        """
        proof = None
        if question.proof_text is not None:
            proof = QuestionProof(
                text=question.proof_text, url=self.shown_url(url=question.proof_url)
            )
        return QuestionDocument(
            day=self.facts.day,
            order=0,
            kind=question.kind,
            title=question.title,
            text=text,
            why=why,
            options=options,
            note_allowed=True,
            proof=proof,
            links=(
                ()
                if question.work is None
                else WorkLinks(facts=self.facts).links_of(work=question.work)
            ),
            work=question.work,
            goal=question.goal_identifier,
            preference=question.preference_identifier,
            asked_on=self.facts.day,
        )

    def _day_text(self, *, day: date) -> str:
        """
        :param day: A day.
        :return: It as read on the day of the list.
        """
        return PlainDay(named_day=day, day=self.facts.day).text

    @staticmethod
    def _gain_of(*, task: AssessedTask) -> str:
        """
        :param task: Begun work.
        :return: Whom finishing it helps most and how much, as somebody judged it.
        """
        judged = {
            beneficiary: size
            for beneficiary, size in task.sizes_by_beneficiary.items()
            if size not in (None, BenefitSize.NONE)
        }
        if not judged:
            return "nobody knows yet whom it helps"
        most = min(judged, key=lambda helped: list(BenefitSize).index(judged[helped]))
        return f"it helps {BENEFICIARY_WORDS[most]} {PLAIN_SIZES[judged[most]]}"

    def _day_to_finish(self, *, task: AssessedTask) -> date:
        """
        :param task: Begun work.
        :return: The Friday a week after its points fit into what the last weeks
            finished of its area, into what the shares plan for it while that is not
            known.
        """
        pace = AreaPace(
            ledger=self.facts.ledger,
            finished=self.facts.goal_review.finished,
            focus_area_name=task.focus_area_name,
        )
        measured_week = pace.measured_week
        points_a_week = (
            pace.planned_week if measured_week is None else measured_week.middle
        )
        weeks = ceil(task.ledger_points / points_a_week)
        return self.facts.monday + timedelta(weeks=weeks, days=4)
