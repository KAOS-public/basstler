"""
Turning the answers stored by the owner's page into entries of the private files, with a
word on every document: what became of it, or why nothing did.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, tzinfo
from enum import StrEnum
from functools import cached_property
from pathlib import Path

from pydantic import TypeAdapter

from basstler.class_property import classproperty
from basstler.json_model import ValidatedJSONModel
from basstler.recommender.commitments import Commitment, Verdict
from basstler.recommender.goals import WorkResult
from basstler.recommender.noted_work import (
    NotedArea,
    NotedKind,
    NotedLength,
    WorkNote,
)
from basstler.recommender.owner_settings import OwnerSetting, OwnerSettings, SnoozeDays
from basstler.recommender.page_answers import (
    EndingOption,
    FindingAnswer,
    FindingVerdict,
    FinishedOption,
    NotNeededAnswer,
    SentenceAnswer,
    NotNeededWord,
    PlaceAnswer,
    QuestionAnswer,
    QuestionKind,
    RightPlace,
    StillWantedOption,
    WaitsForOption,
)
from basstler.recommender.page_document import (
    HasPageAnswer,
    PageCollection,
    PageDocumentPath,
)
from basstler.recommender.page_documents import (
    AnswerNeed,
    FeedbackAction,
    FeedbackDocument,
    FindingAnswerDocument,
    HasAnswerTimes,
    NeedDocument,
    PairAnswerDocument,
    PairVerdict,
    PreferenceDocument,
    PutOffUntil,
    QuestionAnswerDocument,
    QuestionDocument,
    QuestionOption,
    RecommendationDocument,
    SettingAnswerDocument,
    RemarkDocument,
    WorkNoteDocument,
)
from basstler.recommender.page_export import PageExport
from basstler.recommender.page_words import AreaWords
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.private_files import AnsweredFiles, AnsweredRecords
from basstler.recommender.private_inputs import (
    PAGE_PROBLEM_PREFIX,
    BenefitJudgement,
    Correction,
    LostTime,
    NeedStrength,
    OccurrenceOrigin,
    Preference,
    PreferenceDirection,
    Problem,
    ProblemOccurrence,
    SetAsideReason,
    SettingAside,
    StatedPreference,
    UndecidedComparison,
    UndecidedVerdict,
    WorkComparison,
    WorkDone,
    WorkDoneWithoutArea,
)
from basstler.recommender.shown_days import ShownDays, ShownEntry
from basstler.recommender.snoozed_work import (
    ReturnEvent,
    SnoozedWork,
)
from basstler.recommender.work_reference import (
    WorkNamedInFile,
    WorkReference,
    WorkReferenceText,
)
from basstler.recommender.work_renames import WorkRenames
from basstler.text_file import TextFile

# %% what became of an answer


class AnswerUse(StrEnum):
    """
    Whether a document of the page changed what the private files say.
    """

    USED = "used"
    NOT_USED = "not used"
    TAKEN_BACK = "taken back"


@dataclass(frozen=True, kw_only=True)
class AnswerReading:
    """
    What one answer says.
    """

    use: AnswerUse
    """
    Whether it is used.
    """

    explanation: str
    """
    What became of it, or why nothing did.
    """

    records: tuple[HasPageAnswer, ...] = ()
    """
    The entries it makes.
    """

    problem: Problem | None = None
    """
    The problem it met, with that one occurrence.
    """

    correction: Correction | None = None
    """
    What it corrects.
    """

    setting: OwnerSetting | None = None
    """
    What it sets.
    """

    @classmethod
    def refused(cls, *, explanation: str) -> AnswerReading:
        """
        :param explanation: Why the answer cannot be used.
        :return: That it is not; what the files hold of it stays.
        """
        return cls(use=AnswerUse.NOT_USED, explanation=explanation)


@dataclass(frozen=True, kw_only=True)
class AnswerOutcome:
    """
    What became of one document.
    """

    path: PageDocumentPath
    """
    The document.
    """

    reading: AnswerReading
    """
    What it says.
    """

    @property
    def line(self) -> str:
        """
        The outcome in one line.
        """
        return f"{self.reading.use}: {self.path.text} - {self.reading.explanation}"


# %% what answers are read with


class AskedPair(ValidatedJSONModel):
    """
    Two pieces of work the page asked to compare.
    """

    id: str
    """
    The pair's document.
    """

    left: WorkNamedInFile
    """
    The work shown on the left.
    """

    right: WorkNamedInFile
    """
    The work shown on the right.
    """

    repeats: str | None = None
    """
    The earlier pair it asks again, to see whether answers stay the same.
    """

    @classmethod
    def every_pair_in(cls, *, file: Path) -> tuple[AskedPair, ...]:
        """
        :param file: The key written when the pairs were drawn.
        :raises pydantic.ValidationError: If the file is broken.
        :return: The pairs.
        """
        return TypeAdapter(tuple[AskedPair, ...]).validate_python(
            json.loads(TextFile(path=file).read())
        )


@dataclass(frozen=True, kw_only=True)
class AnswerContext:
    """
    What is needed to understand an answer.
    """

    export: PageExport
    """
    The page's documents.
    """

    policy: PriorityPolicy
    """
    The owner's policy.
    """

    settings: OwnerSettings
    """
    The settings in the private folder.
    """

    judgements_by_work_name: dict[str, tuple[BenefitJudgement, ...]]
    """
    The benefit judgements of each piece of work.
    """

    asked_pairs: tuple[AskedPair, ...]
    """
    The comparisons asked for.
    """

    time_zone: tzinfo | None
    """
    Where the owner's days begin and end; ``None`` for the computer's own time zone.
    """

    shown: ShownDays
    """
    What the page showed before, which knows what its documents were about after they
    are gone.
    """

    renames: WorkRenames
    """
    The items that had another name when the page was made.
    """

    work_by_entry_id: dict[str, WorkReference]
    """
    What each entry is about that somebody wrote on the page by hand.
    """

    points_of_extra_work: dict[WorkReference, dict[str, float]]
    """
    What each piece of extra work counts for its area.
    """

    def day_of(self, *, moment: datetime) -> date:
        """
        :param moment: A moment.
        :return: The owner's day then.
        """
        return moment.astimezone(self.time_zone).date()

    @property
    def snooze_days(self) -> int:
        """
        For how many days work is put off without a date.
        """
        return self.settings.in_effect(kind=SnoozeDays).value

    @cached_property
    def pair_by_id(self) -> dict[str, AskedPair]:
        """
        Each of :attr:`asked_pairs` by its document.
        """
        return {pair.id: pair for pair in self.asked_pairs}

    def entry_named(self, *, identifier: str) -> ShownEntry | None:
        """
        :param identifier: The document of an entry.
        :return: The entry, its work under today's name and found by the entry's own
            where it names none; ``None`` when neither the export nor an earlier page
            has it.
        """
        path = PageDocumentPath(
            collection=PageCollection.RECOMMENDATIONS, identifier=identifier
        )
        document = self.export.read(path=path, kind=RecommendationDocument)
        if document is None:
            entry = self.shown.entry_by_id.get(identifier)
        else:
            entry = ShownEntry.of_document(path=path, document=document, day=date.min)
        if entry is not None and entry.work is None:
            work = self.work_by_entry_id.get(identifier)
            entry = replace(
                entry,
                work=work,
                points_by_area=entry.points_by_area
                or self.points_of_extra_work.get(work),
            )
        return self.renames.applied_to(value=entry)

    def question_named(self, *, identifier: str) -> QuestionDocument | None:
        """
        :param identifier: The document of a question.
        :return: The question, its work under today's name; ``None`` when neither the
            export nor an earlier page has it.
        """
        path = PageDocumentPath(
            collection=PageCollection.QUESTIONS, identifier=identifier
        )
        question = self.export.read(path=path, kind=QuestionDocument)
        asked = self.shown.question_by_id.get(identifier)
        if question is None and asked is not None:
            question = asked.document
        return self.renames.applied_to(value=question)

    def solved_problem_ids_of(self, *, work: WorkReference) -> tuple[str, ...]:
        """
        :param work: A piece of work.
        :return: Each problem its judgements say it solves.
        """
        judgements = self.judgements_by_work_name.get(
            WorkReferenceText().caseless_name_of(reference=work), ()
        )
        return tuple(
            dict.fromkeys(
                problem_id
                for judgement in judgements
                for problem_id in judgement.solved_problem_ids
            )
        )


# %% one reader for each collection


@dataclass(frozen=True, kw_only=True)
class AnswerReader[Document: HasAnswerTimes](ABC):
    """
    Reads the answers of one collection.
    """

    context: AnswerContext
    """
    What is needed to understand them.
    """

    @classproperty
    @abstractmethod
    def collection(cls) -> PageCollection:
        """
        The collection.
        """

    @classproperty
    @abstractmethod
    def document_kind(cls) -> type[Document]:
        """
        What its documents hold.
        """

    @classproperty
    def is_deleted_when_undone(cls) -> bool:
        """
        Whether the page takes such an answer back by deleting it, rather than by
        marking it as undone.
        """
        return False

    @abstractmethod
    def read_answer(
        self, *, path: PageDocumentPath, document: Document
    ) -> AnswerReading:
        """
        :param path: A document that was neither left empty nor taken back.
        :param document: What it holds.
        :return: What it says.
        """

    def outcomes(self, *, known: frozenset[PageDocumentPath]) -> list[AnswerOutcome]:
        """
        :param known: The answers the private files hold entries of.
        :return: What became of each answer of the collection, the earliest first, then
            of each one that cannot be read and each one a whole page lacks.
        """
        export = self.context.export
        contents = export.documents_in(collection=self.collection)
        documents = export.every_document_in(
            collection=self.collection, kind=self.document_kind
        )
        without_document = tuple(
            path
            for path in export.paths_without_document
            if path.collection is self.collection
        )
        in_order = sorted(documents, key=lambda path: documents[path].last_change)
        return [
            *(
                AnswerOutcome(
                    path=path,
                    reading=self._read_unless_undone(
                        path=path, document=documents[path]
                    ),
                )
                for path in in_order
            ),
            *(
                AnswerOutcome(
                    path=path,
                    reading=AnswerReading.refused(
                        explanation=(
                            "the page opened it and never wrote it"
                            if contents.get(path) == {}
                            else f"{path.file.as_posix()} does not hold what an "
                            "answer there holds; give the answer on the page again"
                        )
                    ),
                )
                for path in (*contents, *without_document)
                if path not in documents
            ),
            *(
                AnswerOutcome(path=path, reading=self._reading_of_missing(path=path))
                for path in sorted(known)
                if export.is_whole
                and path.collection is self.collection
                and path not in contents
                and path not in without_document
            ),
        ]

    def _read_unless_undone(
        self, *, path: PageDocumentPath, document: Document
    ) -> AnswerReading:
        """
        :param path: An answer.
        :param document: What it holds.
        :return: What it says, that it was taken back when it says so.
        """
        if document.undone:
            return self._reading_of_undone(path=path, how="undone")
        return self.read_answer(path=path, document=document)

    def _reading_of_undone(self, *, path: PageDocumentPath, how: str) -> AnswerReading:
        """
        :param path: An answer the owner took back.
        :param how: What they did with it, in one word.
        :return: That it was taken back.
        """
        return AnswerReading(
            use=AnswerUse.TAKEN_BACK, explanation=f"the answer was {how}"
        )

    def _reading_of_missing(self, *, path: PageDocumentPath) -> AnswerReading:
        """
        :param path: An answer the files know.
        :return: What an answer the files know and the page lacks says: taken back only
            where the page has no other way to say so.
        """
        if self.is_deleted_when_undone:
            return self._reading_of_undone(path=path, how="deleted")
        return AnswerReading.refused(
            explanation="the page lacks it, so what it said earlier stays"
        )


@dataclass(frozen=True, kw_only=True)
class ProblemReader[Document: HasAnswerTimes](AnswerReader[Document], ABC):
    """
    Reads answers that say a problem was met.
    """

    def occurrence_reading(
        self,
        *,
        problem_id: str,
        statement: str,
        occurrence: ProblemOccurrence,
        unknown_words: tuple[str, ...],
    ) -> AnswerReading:
        """
        :param problem_id: The problem met, while no file says another.
        :param statement: What goes wrong, for a problem no file holds yet.
        :param occurrence: The time it was met.
        :param unknown_words: Words of the answer nothing is known of.
        :return: That it was met.
        """
        ignored = "".join(f"; {word!r} is not understood" for word in unknown_words)
        return AnswerReading(
            use=AnswerUse.USED,
            explanation=(
                f"met on {occurrence.day}, counts for problem {problem_id!r}{ignored}"
            ),
            problem=Problem(
                identifier=problem_id, statement=statement, occurrences=(occurrence,)
            ),
        )

    @staticmethod
    def strength_known(*, strength: NeedStrength | str | None) -> NeedStrength:
        """
        :param strength: What the page stored.
        :return: How much it was needed, not stated when nothing understandable says.
        """
        if isinstance(strength, NeedStrength):
            return strength
        return NeedStrength.NOT_STATED

    @staticmethod
    def lost_time_known(*, cost: LostTime | str | None) -> LostTime | None:
        """
        :param cost: What the page stored.
        :return: What it cost, ``None`` when nothing understandable says.
        """
        return cost if isinstance(cost, LostTime) else None

    @staticmethod
    def words_unknown(
        *, strength: NeedStrength | str | None, cost: LostTime | str | None
    ) -> tuple[str, ...]:
        """
        :param strength: What the page stored of how much it was needed.
        :param cost: What it stored of the time lost.
        :return: Those of them nothing is known of.
        """
        known = (NeedStrength, LostTime)
        return tuple(
            word
            for word in (strength, cost)
            if word is not None and not isinstance(word, known)
        )


@dataclass(frozen=True, kw_only=True)
class NeedReader(ProblemReader[NeedDocument]):
    """
    Reads what the owner wrote down when they missed something.
    """

    @classproperty
    def collection(cls) -> PageCollection:
        return PageCollection.NEEDS

    @classproperty
    def document_kind(cls) -> type[NeedDocument]:
        return NeedDocument

    def read_answer(
        self, *, path: PageDocumentPath, document: NeedDocument
    ) -> AnswerReading:
        return self.occurrence_reading(
            problem_id=f"{PAGE_PROBLEM_PREFIX}{path.identifier}",
            statement=document.problem,
            occurrence=ProblemOccurrence(
                day=self.context.day_of(moment=document.at),
                strength=self.strength_known(strength=document.strength),
                origin=OccurrenceOrigin.REAL,
                lost_time=self.lost_time_known(cost=document.cost),
                doing=document.doing,
                instead=document.instead,
                words=document.problem,
                named_solution=document.solution,
                ready_by=document.ready_by,
                page_answer=path,
            ),
            unknown_words=self.words_unknown(
                strength=document.strength, cost=document.cost
            ),
        )


@dataclass(frozen=True, kw_only=True)
class FeedbackReader(ProblemReader[FeedbackDocument]):
    """
    Reads the buttons pressed under the entries of a day's list.
    """

    @classproperty
    def collection(cls) -> PageCollection:
        return PageCollection.FEEDBACK

    @classproperty
    def document_kind(cls) -> type[FeedbackDocument]:
        return FeedbackDocument

    def read_answer(
        self, *, path: PageDocumentPath, document: FeedbackDocument
    ) -> AnswerReading:
        entry = self.context.entry_named(identifier=document.item)
        if entry is None:
            return AnswerReading.refused(
                explanation=f"no page so far had recommendations/{document.item}"
            )
        if entry.work is None:
            return AnswerReading.refused(
                explanation=f"recommendations/{document.item} names no work"
            )
        readings = {
            FeedbackAction.NEEDED: self._read_needed,
            FeedbackAction.NOT_NOW: self._read_not_now,
            FeedbackAction.WRONG_RANK: self._read_wrong_rank,
            FeedbackAction.DONE: self._read_done,
            FeedbackAction.ANSWER: self._read_sentence,
        }
        if document.action not in readings:
            return AnswerReading.refused(
                explanation=f"the button {document.action!r} is not known"
            )
        return readings[document.action](path=path, document=document, entry=entry)

    def _read_needed(
        self,
        *,
        path: PageDocumentPath,
        document: FeedbackDocument,
        entry: ShownEntry,
    ) -> AnswerReading:
        """
        :param path: The answer.
        :param document: What it holds.
        :param entry: The entry it is about.
        :return: That the one problem the work is judged to solve was met, else one of
            the work's own; the work itself earns nothing by it, and it helps less when
            the owner wrote that they can do without it.
        """
        detail = document.detail
        solved = self.context.solved_problem_ids_of(work=entry.work)
        met = self.occurrence_reading(
            problem_id=(
                solved[0]
                if len(solved) == 1
                else Problem.identifier_of_work(work=entry.work)
            ),
            statement=f"What “{entry.title}” would have solved",
            occurrence=ProblemOccurrence(
                day=document.day,
                strength=self.strength_known(strength=detail.strength),
                origin=OccurrenceOrigin.REAL,
                lost_time=self.lost_time_known(cost=detail.cost),
                doing=detail.doing,
                instead=detail.instead,
                named_solution=entry.title,
                page_answer=path,
            ),
            unknown_words=self.words_unknown(
                strength=detail.strength, cost=detail.cost
            ),
        )
        written = " ".join(
            filter(None, (detail.instead, detail.doing, detail.note))
        ).strip()
        if detail.strength is not NeedStrength.WAS_THERE or not NotNeededWord.is_in(
            text=written
        ):
            return met
        return replace(
            met,
            explanation=f"{met.explanation}; counts as little needed, as you said",
            records=(
                NotNeededAnswer(
                    work=entry.work,
                    day=document.day,
                    words=written,
                    page_answer=path,
                ),
            ),
        )

    def _read_not_now(
        self,
        *,
        path: PageDocumentPath,
        document: FeedbackDocument,
        entry: ShownEntry,
    ) -> AnswerReading:
        """
        :param path: The answer.
        :param document: What it holds.
        :param entry: The entry it is about.
        :return: That the work stays away until a day, the settings' when it names none,
            or until what the owner wrote happened.
        """
        detail = document.detail
        until = detail.until_day or document.day + timedelta(
            days=self.context.snooze_days
        )
        reason = "; ".join(
            filter(None, (detail.after and f"after: {detail.after}", detail.note))
        )
        is_after_something = (
            detail.until is PutOffUntil.AFTER or detail.until_day is None
        )
        waits_for = (detail.after or "").strip() or None if is_after_something else None
        has_no_day = waits_for is not None or detail.until is PutOffUntil.NEVER
        snoozed = SnoozedWork(
            work=entry.work,
            until=None if has_no_day else until,
            reason=reason,
            waits_for=waits_for,
            put_off_on=document.day,
            put_off_at=document.last_change,
            page_answer=path,
        )
        if waits_for is not None:
            explanation = (
                f"stays off the list until {waits_for!r}; you are asked which work "
                "that is"
            )
        elif snoozed.until is None:
            explanation = "stays off every list"
        else:
            explanation = f"stays off the list until {snoozed.until}"
        return AnswerReading(
            use=AnswerUse.USED, explanation=explanation, records=(snoozed,)
        )

    def _read_wrong_rank(
        self,
        *,
        path: PageDocumentPath,
        document: FeedbackDocument,
        entry: ShownEntry,
    ) -> AnswerReading:
        """
        :param path: The answer.
        :param document: What it holds.
        :param entry: The entry it is about.
        :return: Where the work belongs, as it was said; no rule changes by it.
        """
        should = document.detail.should
        return AnswerReading(
            use=AnswerUse.USED,
            explanation=f"kept as said: belongs {should or 'elsewhere'}; no rule changed",
            records=(
                PlaceAnswer(
                    work=entry.work,
                    day=document.day,
                    right_place=should if isinstance(should, RightPlace) else None,
                    note=document.detail.note,
                    page_answer=path,
                ),
            ),
        )

    def _read_done(
        self,
        *,
        path: PageDocumentPath,
        document: FeedbackDocument,
        entry: ShownEntry,
    ) -> AnswerReading:
        """
        :param path: The answer.
        :param document: What it holds.
        :param entry: The entry it is about.
        :return: The work done that day for each area it counts for.
        """
        step = WorkDoneWithoutArea(
            work=entry.work,
            day=document.day,
            task_kind=entry.task_kind,
            page_answer=path,
        )
        goes_on = "; the work itself goes on" if step.leaves_work_open else ""
        if not entry.points_by_area:
            return AnswerReading(
                use=AnswerUse.USED,
                explanation=(
                    f"done on {document.day}; counts for no share, because nothing says "
                    f"which area it is for{goes_on}"
                ),
                records=(step,),
            )
        done = tuple(
            WorkDone(
                focus_area_name=area_name,
                day=document.day,
                points=points,
                task_kind=entry.task_kind,
                work=entry.work,
                page_answer=path,
            )
            for area_name, points in entry.points_by_area.items()
        )
        amounts = ", ".join(
            f"{work.points:g} for {work.focus_area_name}" for work in done
        )
        return AnswerReading(
            use=AnswerUse.USED,
            explanation=f"done on {document.day}; points: {amounts}{goes_on}",
            records=done,
        )

    def _read_sentence(
        self,
        *,
        path: PageDocumentPath,
        document: FeedbackDocument,
        entry: ShownEntry,
    ) -> AnswerReading:
        """
        :param path: The answer.
        :param document: What it holds.
        :param entry: The entry it is about.
        :return: What the owner answered the entry's question; a person judges the work
            by it.
        """
        words = (document.detail.note or "").strip()
        if not words:
            return AnswerReading.refused(explanation="it holds no sentence yet")
        return AnswerReading(
            use=AnswerUse.USED,
            explanation="kept as said; the work is not asked about again",
            records=(
                SentenceAnswer(
                    work=entry.work,
                    day=document.day,
                    question=entry.question,
                    words=words,
                    page_answer=path,
                ),
            ),
        )


@dataclass(frozen=True, kw_only=True)
class PreferenceReader(AnswerReader[PreferenceDocument]):
    """
    Reads what the owner wants more or less of.
    """

    @classproperty
    def collection(cls) -> PageCollection:
        return PageCollection.PREFERENCES

    @classproperty
    def document_kind(cls) -> type[PreferenceDocument]:
        return PreferenceDocument

    @classproperty
    def is_deleted_when_undone(cls) -> bool:
        """
        :attr:`AnswerReader.is_deleted_when_undone`: the page deletes a wish.
        """
        return True

    def read_answer(
        self, *, path: PageDocumentPath, document: PreferenceDocument
    ) -> AnswerReading:
        if not isinstance(document.direction, PreferenceDirection):
            return AnswerReading.refused(
                explanation=f"{document.direction!r} is neither more nor less"
            )
        changed_on = self.context.day_of(moment=document.last_change)
        stated = StatedPreference(
            text=document.text,
            direction=document.direction,
            last_day=document.until,
            stated_on=changed_on,
            page_answer=path,
        )
        if document.ended:
            stated = stated.ended_by(day=changed_on - timedelta(days=1))
        until = f"has an effect until {stated.last_day or 'you change it'}"
        area_name = AreaWords(policy=self.context.policy).area_named(word=document.area)
        if area_name is None:
            missing = f"no area {document.area!r}" if document.area else "no area"
            return AnswerReading(
                use=AnswerUse.USED,
                explanation=(
                    f"kept, but moves nothing: {missing}; say in preferences.json which "
                    "plans or areas it is about"
                ),
                records=(stated,),
            )
        return AnswerReading(
            use=AnswerUse.USED,
            explanation=f"{stated.direction} of {area_name}, {until}",
            records=(
                Preference(
                    text=stated.text,
                    direction=stated.direction,
                    last_day=stated.last_day,
                    stated_on=stated.stated_on,
                    focus_area_names=(area_name,),
                    page_answer=path,
                ),
            ),
        )


@dataclass(frozen=True, kw_only=True)
class PairAnswerReader(AnswerReader[PairAnswerDocument]):
    """
    Reads which of two pieces of work helps more.
    """

    @classproperty
    def collection(cls) -> PageCollection:
        return PageCollection.PAIR_ANSWERS

    @classproperty
    def document_kind(cls) -> type[PairAnswerDocument]:
        return PairAnswerDocument

    def read_answer(
        self, *, path: PageDocumentPath, document: PairAnswerDocument
    ) -> AnswerReading:
        pair = self.context.pair_by_id.get(path.identifier)
        if pair is None:
            return AnswerReading.refused(explanation="the key holds no such pair")
        if not isinstance(document.answer, PairVerdict):
            return AnswerReading.refused(
                explanation=f"the answer {document.answer!r} is not known"
            )
        if pair.repeats is not None:
            return AnswerReading.refused(
                explanation=self._repeat_explanation(pair=pair, answer=document.answer)
            )
        record = self._comparison_of(pair=pair, answer=document.answer, path=path)
        explanation = (
            f"{document.answer}: reported, counts for no order"
            if isinstance(record, UndecidedComparison)
            else record.written_name
        )
        return AnswerReading(
            use=AnswerUse.USED, explanation=explanation, records=(record,)
        )

    @staticmethod
    def _comparison_of(
        *, pair: AskedPair, answer: PairVerdict, path: PageDocumentPath
    ) -> WorkComparison | UndecidedComparison:
        """
        :param pair: The pair.
        :param answer: The answer to it.
        :param path: The answer's document.
        :return: The comparison as the orders are scored against it.
        """
        if answer is PairVerdict.LEFT:
            return WorkComparison(
                preferred=pair.left, other=pair.right, page_answer=path
            )
        if answer is PairVerdict.RIGHT:
            return WorkComparison(
                preferred=pair.right, other=pair.left, page_answer=path
            )
        return UndecidedComparison(
            left=pair.left,
            right=pair.right,
            verdict=UndecidedVerdict(answer.value),
            page_answer=path,
        )

    def _repeat_explanation(self, *, pair: AskedPair, answer: PairVerdict) -> str:
        """
        :param pair: A pair asked a second time.
        :param answer: The second answer.
        :return: That it is left out of the test, and whether it agrees with the first.
        """
        left_out = f"asks {pair.repeats} again, so it is left out of the test"
        first = self.context.export.read(
            path=PageDocumentPath(collection=self.collection, identifier=pair.repeats),
            kind=self.document_kind,
        )
        first_pair = self.context.pair_by_id.get(pair.repeats)
        if first is None or first_pair is None:
            return f"{left_out}; the first answer is missing"
        choices = tuple(
            {PairVerdict.LEFT: asked.left, PairVerdict.RIGHT: asked.right}.get(
                given, given
            )
            for asked, given in ((first_pair, first.answer), (pair, answer))
        )
        agrees = choices[0] == choices[1]
        return f"{left_out}; {'the same' if agrees else 'another'} answer as before"


@dataclass(frozen=True, kw_only=True)
class QuestionReader(AnswerReader[QuestionAnswerDocument]):
    """
    Reads the answers to the page's questions.
    """

    @classproperty
    def collection(cls) -> PageCollection:
        return PageCollection.QUESTION_ANSWERS

    @classproperty
    def document_kind(cls) -> type[QuestionAnswerDocument]:
        return QuestionAnswerDocument

    def read_answer(
        self, *, path: PageDocumentPath, document: QuestionAnswerDocument
    ) -> AnswerReading:
        question = self.context.question_named(identifier=path.identifier)
        if question is None:
            return AnswerReading.refused(
                explanation=f"no page so far had questions/{path.identifier}"
            )
        option = question.option_of(key=document.option)
        if option is None:
            return AnswerReading.refused(
                explanation=f"the question offers no {document.option!r}"
            )
        if not isinstance(question.kind, QuestionKind):
            return AnswerReading.refused(
                explanation=f"a question of the kind {question.kind!r} is not known"
            )
        answer = QuestionAnswer(
            kind=question.kind,
            title=question.title,
            option=document.option,
            option_text=option.text,
            answered_at=document.last_change,
            work=question.work,
            goal_identifier=question.goal,
            about_day=question.about_day,
            preference_identifier=question.preference,
            new_day=document.day,
            note=document.note,
            page_answer=path,
        )
        need = question.need_left_by(
            answer=document,
            answered_on=self.context.day_of(moment=document.last_change),
        )
        if question.work is not None and question.kind is QuestionKind.WAITS_FOR:
            return self._waiting(question=question, answer=answer, need=need)
        if need is AnswerNeed.DAY:
            return self._asking_for_day(question=question, answer=answer)
        if need is AnswerNeed.SENTENCE and question.work is None:
            return AnswerReading.refused(
                explanation="write one sentence with it; until then nothing changes"
            )
        if question.kind in (QuestionKind.GOAL_PASSED, QuestionKind.GOAL_CANNOT_BE_MET):
            return self._deciding_aim(question=question, answer=answer, option=option)
        ending = (question.kind, document.option)
        if question.work is not None and ending == (
            QuestionKind.FINISH_OR_CLOSE,
            EndingOption.FINISH,
        ):
            return self._finishing(question=question, answer=answer)
        if question.work is not None and ending == (
            QuestionKind.FINISH_OR_CLOSE,
            EndingOption.CLOSE,
        ):
            return self._closing(answer=answer)
        if question.work is not None and question.kind is QuestionKind.WHAT_LEARNED:
            if document.option == EndingOption.CLOSE:
                return self._closing(answer=answer)
            return self._reopening(question=question, answer=answer)
        correction = self._correction_from(
            path=path, question=question, document=document
        )
        effect = "kept as said" if correction is None else "in corrections.json"
        return AnswerReading(
            use=AnswerUse.USED,
            explanation=f"{question.title}: {option.text} - {effect}",
            records=(answer,),
            correction=correction,
        )

    def _finishing(
        self, *, question: QuestionDocument, answer: QuestionAnswer
    ) -> AnswerReading:
        """
        :param question: How begun work ends.
        :param answer: That it is to be finished.
        :return: Its result by the day chosen, else by the one the question proposed.
        """
        if answer.new_day is not None:
            return self._committing(
                question=question, answer=answer, day=answer.new_day, origin="chosen"
            )
        return self._committing(
            question=question,
            answer=answer,
            day=question.proposed_day,
            origin="proposed, since you chose no other",
        )

    def _waiting(
        self,
        *,
        question: QuestionDocument,
        answer: QuestionAnswer,
        need: AnswerNeed | None,
    ) -> AnswerReading:
        """
        :param question: What work put off waits for.
        :param answer: The answer.
        :param need: What the answer lacks, ``None`` for nothing.
        :return: The work put off until the event the question proposed, until the end
            of the work the note names, which is asked about again, or until the day.
        """
        if need is AnswerNeed.DAY:
            return self._asking_for_day(question=question, answer=answer)
        if need is AnswerNeed.SENTENCE:
            return AnswerReading.refused(
                explanation="write which work you mean; until then nothing changes"
            )
        put_off = SnoozedWork(
            work=answer.work,
            until=None,
            reason=answer.option_text,
            put_off_at=answer.answered_at,
            page_answer=answer.page_answer,
        )
        condition = question.returns_after
        is_told_by_owner = condition is None or condition.event is ReturnEvent.ASKED
        match answer.option:
            case WaitsForOption.ANOTHER:
                put_off = replace(put_off, waits_for=answer.sentence)
                effect = f"waits for {answer.sentence!r}; you are asked whether the "
                effect += "right work was found"
            case WaitsForOption.DAY:
                put_off = replace(put_off, until=answer.new_day)
                effect = f"stays off the list until {answer.new_day}"
            case WaitsForOption.YES if is_told_by_owner:
                answered_on = self.context.day_of(moment=answer.answered_at)
                put_off = replace(put_off, until=answered_on)
                effect = "comes back now"
            case WaitsForOption.YES:
                put_off = replace(put_off, returns_after=condition)
                effect = f"comes back once that is {condition.event}"
            case _:
                return AnswerReading(
                    use=AnswerUse.USED,
                    explanation=f"{question.title}: stays off the list",
                    records=(answer,),
                )
        return AnswerReading(
            use=AnswerUse.USED,
            explanation=f"{question.title}: {effect}",
            records=(answer, put_off),
        )

    @staticmethod
    def _asking_for_day(
        *, question: QuestionDocument, answer: QuestionAnswer
    ) -> AnswerReading:
        """
        :param question: A question whose answer needs a day.
        :param answer: An answer without one, or with one that was over.
        :return: That nothing changes until the owner chooses one; what they wrote is
            kept, and no day is read out of it.
        """
        if answer.new_day is not None:
            return AnswerReading.refused(
                explanation=f"{answer.new_day} was over when you chose it; you are "
                "asked again"
            )
        if answer.sentence is None:
            return AnswerReading.refused(
                explanation="choose the day; until then nothing changes"
            )
        return AnswerReading(
            use=AnswerUse.USED,
            explanation=f"{question.title}: your note is kept, and you are asked again "
            "to choose the day; until then nothing changes",
            records=(answer,),
        )

    @staticmethod
    def _reopening(
        *, question: QuestionDocument, answer: QuestionAnswer
    ) -> AnswerReading:
        """
        :param question: What was learned from stopped work.
        :param answer: That it goes on after all.
        :return: The work as open again, wanted by no day.
        """
        return AnswerReading(
            use=AnswerUse.USED,
            explanation=f"{question.title}: open again, back among the ideas",
            records=(
                answer,
                Commitment(
                    work=answer.work,
                    result=question.result or WorkResult.TOOL,
                    given_at=answer.answered_at,
                    page_answer=answer.page_answer,
                ),
            ),
        )

    def _committing(
        self,
        *,
        question: QuestionDocument,
        answer: QuestionAnswer,
        day: date,
        origin: str,
    ) -> AnswerReading:
        """
        :param question: A question about one piece of work.
        :param answer: That its result is wanted by another day.
        :param day: The day.
        :param origin: Where the day comes from.
        :return: The result by that day.
        """
        return AnswerReading(
            use=AnswerUse.USED,
            explanation=f"{question.title}: to be finished by {day} ({origin})",
            records=(
                answer,
                Commitment(
                    work=answer.work,
                    result=question.result or WorkResult.TOOL,
                    result_text=(
                        None
                        if question.kind is QuestionKind.FINISH_OR_CLOSE
                        else question.title
                    ),
                    day=day,
                    given_at=answer.answered_at,
                    page_answer=answer.page_answer,
                ),
            ),
        )

    def _deciding_aim(
        self,
        *,
        question: QuestionDocument,
        answer: QuestionAnswer,
        option: QuestionOption,
    ) -> AnswerReading:
        """
        :param question: What becomes of a goal, or of a result wanted, that passed or
            cannot be met.
        :param answer: The answer.
        :param option: The option chosen.
        :return: The new day of the goal or the result, else the sentence, which closes
            a single piece of work.
        """
        if option.needs is not AnswerNeed.DAY:
            if answer.work is not None:
                return self._closing(answer=answer)
            return AnswerReading(
                use=AnswerUse.USED,
                explanation=f"{question.title}: {option.text} - kept as said",
                records=(answer,),
            )
        day = answer.new_day
        if answer.work is not None:
            return self._committing(
                question=question, answer=answer, day=day, origin="chosen"
            )
        return AnswerReading(
            use=AnswerUse.USED,
            explanation=f"{question.title}: its last day is now {day}",
            records=(answer,),
        )

    @staticmethod
    def _closing(*, answer: QuestionAnswer) -> AnswerReading:
        """
        :param answer: That begun work stops.
        :return: The verdict, which closes the work; without a note its sentence is
            missing and asked for.
        """
        effect = (
            "stopped; the sentence on what you learned is missing, and you are asked "
            "for it"
            if answer.sentence is None
            else "closed with what you learned"
        )
        return AnswerReading(
            use=AnswerUse.USED,
            explanation=f"{answer.title}: {effect}",
            records=(
                answer,
                Verdict(
                    work=answer.work,
                    text=answer.sentence,
                    given_at=answer.answered_at,
                    page_answer=answer.page_answer,
                ),
            ),
        )

    def _correction_from(
        self,
        *,
        path: PageDocumentPath,
        question: QuestionDocument,
        document: QuestionAnswerDocument,
    ) -> Correction | None:
        """
        :param path: The answer.
        :param question: The question.
        :param document: What the answer holds.
        :return: What it corrects of the work asked about, ``None`` when nothing.
        """
        if question.work is None:
            return None
        day = self.context.day_of(moment=document.last_change)
        nothing = Correction(work=question.work, page_answer=path)
        open_still = replace(nothing, still_open_on=day)
        if question.kind is QuestionKind.WRONG_AREA:
            if document.option not in self.context.policy.focus_area_names:
                return None
            return replace(nothing, focus_area_name=document.option)
        by_option = {
            QuestionKind.STILL_WANTED: {
                StillWantedOption.KEEP: open_still,
                StillWantedOption.DROP: replace(
                    nothing,
                    set_aside=SettingAside(
                        reason=SetAsideReason.DEFERRED,
                        explanation=f"You said on {day} that you do not want it.",
                    ),
                ),
            },
            QuestionKind.FINISHED: {
                FinishedOption.YES: replace(
                    nothing,
                    set_aside=SettingAside(
                        reason=SetAsideReason.DONE_ELSEWHERE,
                        explanation=f"You said on {day} that it is finished.",
                    ),
                ),
                FinishedOption.PARTLY: open_still,
                FinishedOption.NO: open_still,
            },
        }
        return by_option.get(question.kind, {}).get(document.option)


@dataclass(frozen=True, kw_only=True)
class FindingAnswerReader(AnswerReader[FindingAnswerDocument]):
    """
    Reads what the owner thinks of the weekly findings.
    """

    @classproperty
    def collection(cls) -> PageCollection:
        return PageCollection.FINDING_ANSWERS

    @classproperty
    def document_kind(cls) -> type[FindingAnswerDocument]:
        return FindingAnswerDocument

    @classproperty
    def is_deleted_when_undone(cls) -> bool:
        """
        :attr:`AnswerReader.is_deleted_when_undone`: the page deletes an answer to a
        finding.
        """
        return True

    def read_answer(
        self, *, path: PageDocumentPath, document: FindingAnswerDocument
    ) -> AnswerReading:
        if not isinstance(document.answer, FindingVerdict):
            return AnswerReading.refused(
                explanation=f"the answer {document.answer!r} is not known"
            )
        return AnswerReading(
            use=AnswerUse.USED,
            explanation=f"kept as said: {document.answer}",
            records=(
                FindingAnswer(
                    verdict=document.answer,
                    answered_at=document.last_change,
                    note=document.note,
                    page_answer=path,
                ),
            ),
        )


@dataclass(frozen=True, kw_only=True)
class SettingAnswerReader(AnswerReader[SettingAnswerDocument]):
    """
    Reads the values the owner chose for the settings.
    """

    @classproperty
    def collection(cls) -> PageCollection:
        return PageCollection.SETTING_ANSWERS

    @classproperty
    def document_kind(cls) -> type[SettingAnswerDocument]:
        return SettingAnswerDocument

    @classproperty
    def is_deleted_when_undone(cls) -> bool:
        """
        :attr:`AnswerReader.is_deleted_when_undone`: the page deletes the choice of a
        value.
        """
        return True

    def read_answer(
        self, *, path: PageDocumentPath, document: SettingAnswerDocument
    ) -> AnswerReading:
        kind = next(
            (
                kind
                for kind in OwnerSettings.every_kind
                if kind.known_identifier == path.identifier
            ),
            None,
        )
        if kind is None:
            return AnswerReading.refused(explanation="there is no such setting")
        if not kind.offers(value=document.value):
            return AnswerReading.refused(
                explanation=f"{document.value!r} is none of the values offered"
            )
        chosen = kind(
            value=document.value,
            confirmed=True,
            changed_at=document.last_change,
            page_answer=path,
        )
        written = self.context.settings.written(kind=kind)
        if not chosen.is_newer_than(written=written):
            return AnswerReading.refused(
                explanation=f"{OwnerSettings.file_name} is newer: it says "
                f"{written.value} since {written.changed_at}"
            )
        return AnswerReading(
            use=AnswerUse.USED, explanation=f"set to {document.value}", setting=chosen
        )

    def _reading_of_undone(self, *, path: PageDocumentPath, how: str) -> AnswerReading:
        """
        :meth:`AnswerReader._reading_of_undone`, and which value holds again.
        """
        undone = super()._reading_of_undone(path=path, how=how)
        setting = self.context.settings.made_from(answer=path)
        if setting is None:
            return undone
        held = setting.before_answer or OwnerSettings.default_under(
            kind=type(setting), policy=self.context.policy
        )
        return replace(
            undone, explanation=f"{undone.explanation}; back to {held.value}"
        )


@dataclass(frozen=True, kw_only=True)
class WorkNoteReader(AnswerReader[WorkNoteDocument]):
    """
    Reads the work the owner noted that no list held.
    """

    @classproperty
    def collection(cls) -> PageCollection:
        return PageCollection.WORK_NOTES

    @classproperty
    def document_kind(cls) -> type[WorkNoteDocument]:
        return WorkNoteDocument

    def read_answer(
        self, *, path: PageDocumentPath, document: WorkNoteDocument
    ) -> AnswerReading:
        chosen = (
            (document.area, NotedArea),
            (document.kind, NotedKind),
            (document.length, NotedLength),
        )
        unknown = [word for word, kind in chosen if not isinstance(word, kind)]
        if unknown:
            return AnswerReading.refused(
                explanation=f"{unknown[0]!r} is not understood; note the work again"
            )
        note = WorkNote(
            day=document.day,
            area=document.area,
            kind=document.kind,
            length=document.length,
            text=document.text,
            page_answer=path,
        )
        return AnswerReading(
            use=AnswerUse.USED,
            explanation=f"noted for {note.day}; counts {note.length.points:g} points",
            records=(note,),
        )


@dataclass(frozen=True, kw_only=True)
class RemarkReader(AnswerReader[RemarkDocument]):
    """
    Reads what the owner would change, which only its own document keeps.
    """

    @classproperty
    def collection(cls) -> PageCollection:
        return PageCollection.REMARKS

    @classproperty
    def document_kind(cls) -> type[RemarkDocument]:
        return RemarkDocument

    def read_answer(
        self, *, path: PageDocumentPath, document: RemarkDocument
    ) -> AnswerReading:
        if document.outcome is not None:
            return AnswerReading(
                use=AnswerUse.USED, explanation=f"read: {document.outcome}"
            )
        return AnswerReading.refused(
            explanation=f"nobody read it yet: \u201c{document.text}\u201d; propose a "
            f"rule, then write what became of it as outcome in {path.file.as_posix()}"
        )


# %% the whole page


ANSWER_READERS: tuple[type[AnswerReader], ...] = (
    NeedReader,
    FeedbackReader,
    PreferenceReader,
    PairAnswerReader,
    QuestionReader,
    FindingAnswerReader,
    SettingAnswerReader,
    WorkNoteReader,
    RemarkReader,
)
"""
The reader of each collection the page stores answers in.
"""


@dataclass(frozen=True, kw_only=True)
class CollectedAnswers:
    """
    What became of every answer of an export.
    """

    outcomes: tuple[AnswerOutcome, ...]
    """
    What became of each.
    """

    files: AnsweredFiles
    """
    The private files with the answers.
    """

    @classmethod
    def collected(
        cls, *, context: AnswerContext, files: AnsweredFiles, day: date
    ) -> CollectedAnswers:
        """
        :param context: The export and what is needed to understand it.
        :param files: The private files as they are.
        :param day: The day of the run.
        :return: What the answers make of the files.
        """
        known = files.known_answers
        outcomes = tuple(
            outcome
            for reader in ANSWER_READERS
            for outcome in reader(context=context).outcomes(known=known)
        )
        used = [
            outcome for outcome in outcomes if outcome.reading.use is AnswerUse.USED
        ]
        answered = AnsweredRecords(
            records_by_answer={
                outcome.path: outcome.reading.records for outcome in used
            },
            problem_by_answer={
                outcome.path: outcome.reading.problem
                for outcome in used
                if outcome.reading.problem is not None
            },
            corrections=tuple(
                outcome.reading.correction
                for outcome in used
                if outcome.reading.correction is not None
            ),
            settings=tuple(
                outcome.reading.setting
                for outcome in used
                if outcome.reading.setting is not None
            ),
            withdrawn=frozenset(
                outcome.path
                for outcome in outcomes
                if outcome.reading.use is AnswerUse.TAKEN_BACK
            ),
            day=day,
        )
        return cls(outcomes=outcomes, files=files.with_answers(answered=answered))

    def report_lines(self) -> tuple[str, ...]:
        """
        :return: A line for each document, a count of them, the comparisons that put
            neither first, then the problems that may be the same.
        """
        counts = Counter(outcome.reading.use for outcome in self.outcomes)
        undecided = Counter(
            comparison.verdict for comparison in self.files.comparisons.undecided
        )
        return (
            *(outcome.line for outcome in self.outcomes),
            ", ".join(f"{counts[use]} {use}" for use in AnswerUse),
            f"comparisons: {len(self.files.comparisons.comparisons)} put one first, "
            + ", ".join(
                f"{undecided[verdict]} {verdict}" for verdict in UndecidedVerdict
            ),
            *(match.line for match in self.files.problems.likely_matches),
        )
