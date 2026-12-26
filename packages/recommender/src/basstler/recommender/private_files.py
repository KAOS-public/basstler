"""
The files of the private folder that the page's answers change.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path

from basstler.recommender.commitments import (
    Commitment,
    Commitments,
    Verdict,
    Verdicts,
)
from basstler.recommender.noted_work import WorkNote, WorkNotes
from basstler.recommender.owner_settings import OwnerSetting, OwnerSettings
from basstler.recommender.page_answers import (
    FindingAnswer,
    NotNeededAnswer,
    SentenceAnswer,
    PageAnswers,
    PlaceAnswer,
    QuestionAnswer,
)
from basstler.recommender.page_document import HasPageAnswer, PageDocumentPath
from basstler.recommender.private_inputs import (
    Correction,
    Corrections,
    Preference,
    Preferences,
    PrivateInputs,
    Problem,
    ProblemOccurrence,
    Problems,
    StatedPreference,
    UndecidedComparison,
    WorkComparison,
    WorkComparisons,
    WorkDone,
    WorkDoneWithoutArea,
    WorkLog,
)
from basstler.recommender.snoozed_work import SnoozedWork, SnoozedWorks

# %% what one run learned


@dataclass(frozen=True, kw_only=True)
class AnsweredRecords:
    """
    What the answers read in one run say, to be brought into the files.
    """

    records_by_answer: dict[PageDocumentPath, tuple[HasPageAnswer, ...]]
    """
    The entries each answer makes, which replace those it made before.
    """

    problem_by_answer: dict[PageDocumentPath, Problem]
    """
    For an answer that met a problem: the problem it belongs to while no file says
    otherwise, with that one occurrence.
    """

    corrections: tuple[Correction, ...]
    """
    What the answers correct, the earliest answer first.
    """

    settings: tuple[OwnerSetting, ...]
    """
    What the owner chose.
    """

    withdrawn: frozenset[PageDocumentPath]
    """
    The answers taken back.
    """

    day: date
    """
    The day of the run.
    """

    def brought_into[Record: HasPageAnswer](
        self, *, records: Collection[Record], kind: type[Record]
    ) -> tuple[Record, ...]:
        """
        :param records: The entries of one kind a file holds.
        :param kind: The kind.
        :return: The entries with each answer's own in place of its earlier ones, those
            of answers taken back left out and new ones last.
        """
        merged: list[Record] = []
        placed = set()
        for record in records:
            answer = record.page_answer
            if answer in self.records_by_answer:
                if answer not in placed:
                    merged += self._records_of(answer=answer, kind=kind)
                placed.add(answer)
            elif answer not in self.withdrawn:
                merged.append(record)
        for answer in self.records_by_answer:
            if answer not in placed:
                merged += self._records_of(answer=answer, kind=kind)
        return tuple(merged)

    def _records_of[Record: HasPageAnswer](
        self, *, answer: PageDocumentPath, kind: type[Record]
    ) -> list[Record]:
        """
        :param answer: An answer.
        :param kind: A kind of entry.
        :return: The entries of that kind it makes.
        """
        return [
            record for record in self.records_by_answer[answer] if type(record) is kind
        ]


# %% the files


@dataclass(frozen=True, kw_only=True)
class AnsweredFiles:
    """
    The private files that answers are brought into.
    """

    problems: Problems
    """
    The problems met.
    """

    corrections: Corrections
    """
    The corrections of plans and issues.
    """

    preferences: Preferences
    """
    The wishes.
    """

    work_log: WorkLog
    """
    The work done.
    """

    comparisons: WorkComparisons
    """
    The comparisons.
    """

    snoozed: SnoozedWorks
    """
    The work put off.
    """

    page_answers: PageAnswers
    """
    The answers no other file holds.
    """

    settings: OwnerSettings
    """
    The chosen settings.
    """

    commitments: Commitments
    """
    The results wanted by a day.
    """

    verdicts: Verdicts
    """
    What was learned from closed work.
    """

    work_notes: WorkNotes
    """
    The work noted by hand.
    """

    @classmethod
    def read_from(cls, *, folder: Path) -> AnsweredFiles:
        """
        :param folder: The private folder.
        :raises pydantic.ValidationError: If one of the files is broken.
        :return: The files.
        """
        return cls(
            problems=Problems.read_from(folder=folder),
            corrections=Corrections.read_from(folder=folder),
            preferences=Preferences.read_from(folder=folder),
            work_log=WorkLog.read_from(folder=folder),
            comparisons=WorkComparisons.read_from(folder=folder),
            snoozed=SnoozedWorks.read_from(folder=folder),
            page_answers=PageAnswers.read_from(folder=folder),
            settings=OwnerSettings.read_from(folder=folder),
            commitments=Commitments.read_from(folder=folder),
            verdicts=Verdicts.read_from(folder=folder),
            work_notes=WorkNotes.read_from(folder=folder),
        )

    @property
    def every_file(self) -> tuple[PrivateInputs, ...]:
        """
        Each file.
        """
        return (
            self.problems,
            self.corrections,
            self.preferences,
            self.work_log,
            self.comparisons,
            self.snoozed,
            self.page_answers,
            self.settings,
            self.commitments,
            self.verdicts,
            self.work_notes,
        )

    def write_changed(self, *, folder: Path, earlier: AnsweredFiles) -> tuple[str, ...]:
        """
        :param folder: The private folder.
        :param earlier: The files as they are there.
        :return: The name of each file written, only those that differ.
        """
        changed = [
            file
            for file, before in zip(self.every_file, earlier.every_file, strict=True)
            if file != before
        ]
        for file in changed:
            file.write_to(folder=folder)
        return tuple(file.file_name for file in changed)

    @property
    def known_answers(self) -> frozenset[PageDocumentPath]:
        """
        Each answer some entry of the files was made from.
        """
        records = (
            *(
                occurrence
                for problem in self.problems.problems
                for occurrence in problem.occurrences
            ),
            *self.corrections.corrections,
            *self.preferences.preferences,
            *self.preferences.unplaced,
            *self.work_log.work_done,
            *self.work_log.without_area,
            *self.comparisons.comparisons,
            *self.comparisons.undecided,
            *self.snoozed.works,
            *self.page_answers.places,
            *self.page_answers.not_needed,
            *self.page_answers.questions,
            *self.page_answers.findings,
            *self.commitments.works,
            *self.verdicts.works,
            *self.settings.settings,
            *self.work_notes.notes,
        )
        return frozenset(
            record.page_answer for record in records if record.page_answer is not None
        )

    # %% bringing answers in

    def with_answers(self, *, answered: AnsweredRecords) -> AnsweredFiles:
        """
        :param answered: What one run learned.
        :return: The files with it; the same run over them again changes nothing.
        """
        settings = self.settings.without_answers(withdrawn=answered.withdrawn)
        for setting in answered.settings:
            settings = settings.with_setting(changed=setting)
        return AnsweredFiles(
            problems=self._problems_with(answered=answered),
            corrections=self._corrections_with(answered=answered),
            preferences=self._preferences_with(answered=answered),
            work_log=WorkLog(
                work_done=answered.brought_into(
                    records=self.work_log.work_done, kind=WorkDone
                ),
                without_area=answered.brought_into(
                    records=self.work_log.without_area, kind=WorkDoneWithoutArea
                ),
            ),
            comparisons=WorkComparisons(
                comparisons=answered.brought_into(
                    records=self.comparisons.comparisons, kind=WorkComparison
                ),
                undecided=answered.brought_into(
                    records=self.comparisons.undecided, kind=UndecidedComparison
                ),
            ),
            snoozed=SnoozedWorks(
                works=answered.brought_into(
                    records=self.snoozed.works, kind=SnoozedWork
                )
            ),
            page_answers=PageAnswers(
                places=answered.brought_into(
                    records=self.page_answers.places, kind=PlaceAnswer
                ),
                not_needed=answered.brought_into(
                    records=self.page_answers.not_needed, kind=NotNeededAnswer
                ),
                sentences=answered.brought_into(
                    records=self.page_answers.sentences, kind=SentenceAnswer
                ),
                questions=answered.brought_into(
                    records=self.page_answers.questions, kind=QuestionAnswer
                ),
                findings=answered.brought_into(
                    records=self.page_answers.findings, kind=FindingAnswer
                ),
            ),
            settings=settings,
            commitments=Commitments(
                works=Commitment.last_words_among(
                    words=answered.brought_into(
                        records=self.commitments.works, kind=Commitment
                    )
                )
            ),
            verdicts=Verdicts(
                works=Verdict.last_words_among(
                    words=answered.brought_into(
                        records=self.verdicts.works, kind=Verdict
                    )
                )
            ),
            work_notes=WorkNotes(
                notes=answered.brought_into(
                    records=self.work_notes.notes, kind=WorkNote
                )
            ),
        )

    def _problems_with(self, *, answered: AnsweredRecords) -> Problems:
        """
        :param answered: What one run learned.
        :return: The problems, each occurrence where the file already has it, else in
            the problem the answer names; one whose only occurrences were taken back or
            moved away is gone.
        """
        placed: set[PageDocumentPath] = set()
        problems: dict[str, Problem] = {}
        for problem in self.problems.problems:
            updated = self._with_updated_occurrences(problem=problem, answered=answered)
            placed |= {
                occurrence.page_answer
                for occurrence in updated.occurrences
                if occurrence.page_answer is not None
            }
            is_left_empty = updated.is_from_page and not updated.occurrences
            if not is_left_empty:
                problems[problem.identifier] = updated
        for answer, named in answered.problem_by_answer.items():
            if answer in placed:
                continue
            home = problems.get(named.identifier, replace(named, occurrences=()))
            problems[named.identifier] = replace(
                home, occurrences=(*home.occurrences, *named.occurrences)
            )
        return Problems(problems=tuple(problems.values()))

    @staticmethod
    def _with_updated_occurrences(
        *, problem: Problem, answered: AnsweredRecords
    ) -> Problem:
        """
        :param problem: A problem of the file.
        :param answered: What one run learned.
        :return: The problem with what the answers now say of its occurrences; what a
            reader added to one stays.
        """
        occurrences: list[ProblemOccurrence] = []
        statement = problem.statement
        for occurrence in problem.occurrences:
            answer = occurrence.page_answer
            if answer in answered.withdrawn:
                continue
            named = answered.problem_by_answer.get(answer)
            if named is None:
                occurrences.append(occurrence)
                continue
            [told] = named.occurrences
            if statement == occurrence.words and told.words is not None:
                statement = told.words
            occurrences.append(
                replace(
                    told,
                    evidence_url=occurrence.evidence_url,
                    focus_area_name=occurrence.focus_area_name,
                )
            )
        return replace(problem, statement=statement, occurrences=tuple(occurrences))

    def _corrections_with(self, *, answered: AnsweredRecords) -> Corrections:
        """
        :param answered: What one run learned.
        :return: The corrections, without what earlier answers corrected of work the
            answers were taken back for or are read again for, then with what they say.
        """
        read_again = {correction.page_answer for correction in answered.corrections}
        by_work_name = {
            correction.work_name: (
                correction.without_answer
                if correction.page_answer in read_again | answered.withdrawn
                else correction
            )
            for correction in self.corrections.corrections
        }
        for correction in answered.corrections:
            earlier = by_work_name.get(correction.work_name)
            by_work_name[correction.work_name] = (
                correction
                if earlier is None
                else earlier.with_answer(correction=correction)
            )
        return Corrections(
            corrections=tuple(
                correction
                for correction in by_work_name.values()
                if not correction.corrects_nothing
            )
        )

    def _preferences_with(self, *, answered: AnsweredRecords) -> Preferences:
        """
        :param answered: What one run learned.
        :return: The wishes; one taken back ended or replaced by a newer one ended the day
            before, and one a reader said the plans or areas of keeps them.
        """
        placed = {
            preference.page_answer: preference
            for preference in self.preferences.preferences
            if preference.page_answer is not None
        }
        kept = replace(
            answered,
            withdrawn=frozenset(),
            records_by_answer={
                answer: tuple(
                    self._placed_as(stated=record, earlier=placed.get(answer))
                    if type(record) is StatedPreference
                    else record
                    for record in records
                )
                for answer, records in answered.records_by_answer.items()
            },
        )
        last_day = answered.day - timedelta(days=1)
        placed_wishes, unplaced_wishes = (
            tuple(
                stated.ended_by(day=last_day)
                if stated.page_answer in answered.withdrawn
                else stated
                for stated in kept.brought_into(records=wishes, kind=kind)
            )
            for wishes, kind in (
                (self.preferences.preferences, Preference),
                (self.preferences.unplaced, StatedPreference),
            )
        )
        return Preferences(
            preferences=tuple(
                wish.ended_by(day=last_day)
                if any(wish.is_replaced_by(other=other) for other in placed_wishes)
                else wish
                for wish in placed_wishes
            ),
            unplaced=unplaced_wishes,
        )

    @staticmethod
    def _placed_as(
        *, stated: StatedPreference, earlier: Preference | None
    ) -> StatedPreference:
        """
        :param stated: A wish naming no area.
        :param earlier: The same wish as a reader placed it, ``None`` when none did.
        :return: The wish, about what the reader said.
        """
        if earlier is None:
            return stated
        return replace(
            earlier,
            text=stated.text,
            direction=stated.direction,
            last_day=stated.last_day,
            stated_on=stated.stated_on,
        )
