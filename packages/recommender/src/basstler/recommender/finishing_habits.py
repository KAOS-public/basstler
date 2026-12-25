"""
What the past shows of starting work and of bringing it to an end.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from functools import cached_property

from basstler.github.issue import DatedIssue
from basstler.recommender.page_documents import LinkKind, PageLink
from basstler.recommender.work_findings import FindingConfidence, WorkFinding
from basstler.recommender.work_habit import WorkHabit
from basstler.recommender.wording import CountedNoun
from basstler.recommender.work_past import Outcome, PlannedPiece, WorkEnd, WorkGroup

# %% started and not finished


@dataclass(frozen=True, kw_only=True)
class TopicOfPlans:
    """
    A plan and those that go on with it, which are named after it.
    """

    plan_id: str
    """
    The plan whose name all the others begin with.
    """

    piece_count: int
    """
    How many of the pieces looked at are in any of them.
    """

    group: WorkGroup | None
    """
    What those pieces are for, ``None`` when they are not all for the same.
    """

    @property
    def text(self) -> str:
        """
        Such as ``one tool, garden shed``.
        """
        kind = "tool" if self.group is WorkGroup.TOOLS else "topic"
        return f"one {kind}, {self.plan_id.replace('-', ' ')}"


@dataclass(frozen=True, kw_only=True)
class HalfFinishedWork(WorkHabit):
    """
    How much work is started and not finished, and how that changed.
    """

    limits: tuple[timedelta, ...] = (
        timedelta(days=30),
        timedelta(days=60),
        timedelta(days=90),
    )
    """
    The times after the start the end of work is looked for in, at least two, rising.
    """

    untouched_for: timedelta = timedelta(days=21)
    """
    How long nobody touched a piece for it to be told apart.
    """

    @cached_property
    def open_count_by_day(self) -> dict[date, int]:
        """
        How many pieces were half finished on the first day of each month and on the day
        of the look.
        """
        start = self.past.record_start.date()
        looked_on = self.past.looked_at.date()
        days = (
            start + timedelta(days=count)
            for count in range(1, (looked_on - start).days)
        )
        counts = {
            day: len(
                self.past.half_finished_at(moment=datetime.combine(day, time(), UTC))
            )
            for day in days
            if day.day == 1
        }
        return counts | {
            looked_on: len(self.past.half_finished_at(moment=self.past.looked_at))
        }

    @cached_property
    def judged_pieces(self) -> tuple[PlannedPiece, ...]:
        """
        The followed pieces old enough to know what became of them by the last limit,
        which are the same ones for every limit.
        """
        return tuple(
            piece
            for piece in self.past.followed_pieces
            if piece.started_at <= self._latest_judged_start
        )

    @property
    def _latest_judged_start(self) -> datetime:
        """
        The latest moment a piece old enough began at.
        """
        return self.past.looked_at - self.limits[-1]

    @property
    def outcomes(self) -> dict[timedelta, Outcome]:
        """
        What became of the same pieces within each limit.
        """
        return {
            limit: self.past.outcome_within(limit=limit, pieces=self.judged_pieces)
            for limit in self.limits
        }

    @property
    def outcome_of_the_rest(self) -> Outcome:
        """
        What became by the second limit of those of them still open at the first.
        """
        first, second = self.limits[:2]
        rest = tuple(
            piece
            for piece in self.judged_pieces
            if piece.ended_at is None or piece.ended_at - piece.started_at > first
        )
        return self.past.outcome_within(limit=second, pieces=rest)

    @cached_property
    def _untouched_pieces(self) -> tuple[PlannedPiece, ...]:
        """
        The half finished pieces nobody touched for :attr:`untouched_for`.
        """
        return tuple(
            piece
            for piece in self.open_pieces
            if piece.change_days[-1] <= self._latest_untouched_day
        )

    @property
    def _latest_untouched_day(self) -> date:
        """
        The latest day such a piece was last touched on.
        """
        return (self.past.looked_at - self.untouched_for).date()

    @property
    def untouched_count(self) -> int:
        """
        How many half finished pieces nobody touched for :attr:`untouched_for`.
        """
        return len(self._untouched_pieces)

    @property
    def _untouched_text(self) -> str:
        """
        A sentence on :attr:`untouched_count`, and how many of them anything happened to
        on GitHub since.
        """
        active_count = sum(
            piece.open_pull_request is not None
            and piece.open_pull_request.updated_at.date() > self._latest_untouched_day
            for piece in self._untouched_pieces
        )
        return (
            f"{self.untouched_count} of the {len(self.open_pieces)} were not touched "
            f"for {self.untouched_for.days} days; on GitHub something happened to "
            f"{active_count} of them since."
        )

    @property
    def _finished_text(self) -> str:
        """
        Sentences on how many of the same pieces were finished by each limit, and on the
        pieces that say nothing of it.
        """
        if not self.judged_pieces:
            return (
                "No piece is old enough to say how many are finished within "
                f"{self.limits[-1].days} days."
            )
        first, second = self.limits[:2]
        first_count, *later_counts = (
            outcome.finished_count for outcome in self.outcomes.values()
        )
        later = " and ".join(
            f"{count} within {limit.days}"
            for limit, count in zip(self.limits[1:], later_counts, strict=True)
        )
        rest = self.outcome_of_the_rest
        judged = CountedNoun(count=len(self.judged_pieces), singular="piece").text
        old_starts = [
            piece
            for piece in self.past.pieces
            if piece.started_at is not None
            and piece.started_at <= self._latest_judged_start
        ]
        set_aside_count = sum(piece.is_set_aside for piece in old_starts)
        unseen_count = len(old_starts) - set_aside_count - len(self.judged_pieces)
        return (
            f"Of {judged} begun at least {self.limits[-1].days} days ago, "
            f"{self._were(count=first_count)} finished within {first.days} days, "
            f"{later}. Of {rest.case_count} still open after {first.days} days, "
            f"{self._were(count=rest.finished_count)} finished in the "
            f"{(second - first).days} days after. Left out: {unseen_count} whose start "
            f"nobody saw, {set_aside_count} put off or handed over, and all younger "
            "ones."
        )

    @staticmethod
    def _were(*, count: int) -> str:
        """
        :param count: How many pieces.
        :return: Such as ``1 was`` or ``3 were``.
        """
        return f"{count} {'was' if count == 1 else 'were'}"

    @cached_property
    def open_pieces(self) -> tuple[PlannedPiece, ...]:
        """
        The pieces half finished now.
        """
        return self.past.half_finished_at(moment=self.past.looked_at)

    @cached_property
    def largest_topic(self) -> TopicOfPlans:
        """
        The topic most of them belong to, when there is any.
        """
        plan_ids = {piece.reference.plan_id for piece in self.open_pieces}
        pieces_by_topic: dict[str, list[PlannedPiece]] = defaultdict(list)
        for piece in self.open_pieces:
            own_plan_id = piece.reference.plan_id
            topic = min(
                (
                    plan_id
                    for plan_id in plan_ids
                    if f"{own_plan_id}-".startswith(f"{plan_id}-")
                ),
                key=len,
            )
            pieces_by_topic[topic].append(piece)
        topic, pieces = max(pieces_by_topic.items(), key=lambda entry: len(entry[1]))
        groups = {piece.group for piece in pieces}
        return TopicOfPlans(
            plan_id=topic,
            piece_count=len(pieces),
            group=groups.pop() if len(groups) == 1 else None,
        )

    @property
    def _text(self) -> str:
        """
        How many pieces are open, where most of them are and what they lack.
        """
        open_count = len(self.open_pieces)
        plan_count = len({piece.reference.plan_id for piece in self.open_pieces})
        pieces = CountedNoun(count=open_count, singular="piece").text
        plans = CountedNoun(count=plan_count, singular="plan").text
        verb = "is" if open_count == 1 else "are"
        text = f"About {pieces} {verb} started and not finished, in {plans}"
        if plan_count > 1 and self.largest_topic.piece_count > 1:
            text += (
                f"; {self.largest_topic.piece_count} of them are parts of "
                f"{self.largest_topic.text}"
            )
        return f"{text}.{self._pull_request_text}"

    @cached_property
    def _open_pull_requests(self) -> tuple[DatedIssue, ...]:
        """
        Their open pull requests, once each, the one of the piece begun first leading.
        """
        return tuple(
            dict.fromkeys(
                piece.open_pull_request
                for piece in self.open_pieces
                if piece.open_pull_request is not None
            )
        )

    @cached_property
    def ready_pull_requests(self) -> tuple[DatedIssue, ...]:
        """
        Those of them their author marked ready.
        """
        return tuple(
            pull_request
            for pull_request in self._open_pull_requests
            if not pull_request.is_draft
        )

    @property
    def _pull_request_text(self) -> str:
        """
        A sentence on their open pull requests, empty without any.
        """
        count = len(self._open_pull_requests)
        if not count:
            return ""
        ready_count = len(self.ready_pull_requests)
        draft_count = count - ready_count
        ready = f"{ready_count} {'is' if ready_count == 1 else 'are'} marked ready"
        drafts = (
            "1 is still a draft"
            if draft_count == 1
            else f"{draft_count} are still drafts"
        )
        standing = ", ".join(
            text
            for text, known in ((ready, ready_count), (drafts, draft_count))
            if known
        )
        verb = "has" if count == 1 else "have"
        return f" {count} {verb} an open pull request: {standing}."

    @property
    def _advice(self) -> str:
        """
        Which work to bring to an end, and how.
        """
        ready_count = len(self.ready_pull_requests)
        ending = "or close it with a sentence on what you learned."
        if not ready_count:
            return f"This week, end one open piece: finish it, {ending}"
        which = "the one that is ready"
        if ready_count > 1:
            which = f"one of the {ready_count} ready ones"
        return f"End {which}: merge it, {ending}"

    def finding(self) -> WorkFinding | None:
        open_count = len(self.open_pieces)
        if not open_count:
            return None
        start = self.past.record_start
        counts = ", ".join(
            f"{day.day} {day:%B} {count}"
            for day, count in self.open_count_by_day.items()
        )
        open_pieces = CountedNoun(count=open_count, singular="piece").text
        return WorkFinding(
            id="half-finished-work",
            week=self.monday,
            title=f"{open_pieces} of planned work started and not finished",
            text=self._text,
            evidence=(
                f"{self._untouched_text} {self._finished_text} Open at the start of "
                f"each month and now: {counts}. The record begins on {start.day} "
                f"{start:%B}, so "
                "the first numbers are too low. Another explanation: some pieces wait "
                "for a reviewer or for other work, and some may be over without a plan "
                "saying so. Pull requests of repositories that cannot be read, papers "
                "and private work are not seen."
            ),
            basis=self.basis_of(case_count=open_count),
            confidence=FindingConfidence.MEDIUM,
            try_this=self._advice,
            links=tuple(
                PageLink(
                    kind=LinkKind.PULL_REQUEST,
                    title=pull_request.title,
                    url=pull_request.url,
                    state="open, marked ready",
                    read_at=self.past.looked_at,
                )
                for pull_request in self.ready_pull_requests
            ),
        )


# %% where work stops


@dataclass(frozen=True, kw_only=True)
class QuietPiece:
    """
    A piece nobody touched for a long time.
    """

    piece: PlannedPiece
    """
    The piece.
    """

    last_day: date
    """
    The last day it was worked on before.
    """

    @property
    def days_after_start(self) -> int:
        """
        How long after its start it was last worked on.
        """
        return (self.last_day - self.piece.started_at.date()).days


@dataclass(frozen=True, kw_only=True)
class StopsInTheFirstDays(WorkHabit):
    """
    Whether work that stops does so sooner after its start than work that is finished is
    over.
    """

    pause: timedelta = timedelta(days=21)
    """
    How long nobody has to touch a piece for it to count as quiet.
    """

    first_days: int = 3
    """
    How many days after the start are its first days.
    """

    least_extra_share: float = 0.15
    """
    How much larger the part last touched in its first days has to be among the quiet
    pieces than among the finished ones, to say anything.
    """

    @cached_property
    def known_pieces(self) -> tuple[PlannedPiece, ...]:
        """
        The followed pieces that began long enough ago to have gone quiet.
        """
        latest_start = self.past.looked_at - self.pause
        return tuple(
            piece
            for piece in self.past.followed_pieces
            if piece.started_at <= latest_start
        )

    @cached_property
    def quiet_pieces(self) -> tuple[QuietPiece, ...]:
        """
        Those of them that went quiet, the one started first leading.
        """
        return tuple(
            QuietPiece(piece=piece, last_day=last_day)
            for piece in self.known_pieces
            if (
                last_day := piece.went_quiet_on(
                    pause=self.pause, looked_at=self.past.looked_at
                )
            )
            is not None
        )

    @cached_property
    def finished_pieces(self) -> tuple[PlannedPiece, ...]:
        """
        Those of :attr:`known_pieces` that were finished without going quiet.
        """
        quiet = {quiet.piece.reference for quiet in self.quiet_pieces}
        return tuple(
            piece
            for piece in self.known_pieces
            if piece.end is WorkEnd.FINISHED and piece.reference not in quiet
        )

    @property
    def early_quiet_count(self) -> int:
        """
        How many quiet pieces were last touched in their first days.
        """
        return self._early_count_among(
            days_after_start=(quiet.days_after_start for quiet in self.quiet_pieces)
        )

    @property
    def early_finished_count(self) -> int:
        """
        How many finished pieces were last touched in their first days.
        """
        return self._early_count_among(
            days_after_start=(
                (piece.change_days[-1] - piece.started_at.date()).days
                for piece in self.finished_pieces
            )
        )

    def _early_count_among(self, *, days_after_start: Iterable[int]) -> int:
        """
        :param days_after_start: How long after its start each piece was last touched.
        :return: How many of them were so in their first days.
        """
        return sum(days <= self.first_days for days in days_after_start)

    def finding(self) -> WorkFinding | None:
        quiet_count = len(self.quiet_pieces)
        finished_count = len(self.finished_pieces)
        if not quiet_count or not finished_count:
            return None
        quiet_share = self.early_quiet_count / quiet_count
        finished_share = self.early_finished_count / finished_count
        if quiet_share < finished_share + self.least_extra_share:
            return None
        return WorkFinding(
            id="stops-in-the-first-days",
            week=self.monday,
            title="Work that stops, stops in its first days",
            text=(
                f"{self.early_quiet_count} of the {quiet_count} pieces that lay still "
                f"for {self.pause.days} days were last touched within "
                f"{self.first_days} days after they began. Of the finished ones it "
                f"were {self.early_finished_count} of {finished_count}."
            ),
            evidence=(
                f"{len(self.known_pieces)} pieces followed from their start. Another "
                "explanation: a small piece is worked on in its first days only, and "
                "some then wait for review."
            ),
            basis=self.basis_of(case_count=min(quiet_count, finished_count)),
            confidence=FindingConfidence.MEDIUM,
            try_this=(
                "On the day you start a piece, choose the day of its next step before "
                "you open anything new."
            ),
        )


# %% ideas nobody started


@dataclass(frozen=True, kw_only=True)
class IdeasThatWait(WorkHabit):
    """
    Whether what is not started soon after it was written down is started later.
    """

    soon: timedelta = timedelta(weeks=2)
    """
    How long after it was written a piece counts as started soon.
    """

    later: timedelta = timedelta(days=30)
    """
    How long after that its start is looked for.
    """

    most_late_share: float = 0.25
    """
    Below which part of them started later they count as ideas.
    """

    @cached_property
    def waiting_pieces(self) -> tuple[PlannedPiece, ...]:
        """
        The pieces not started or over soon, written long enough ago to know.
        """
        latest_written = self.past.looked_at - self.soon - self.later
        return tuple(
            piece
            for piece in self.past.pieces
            if not piece.is_set_aside
            and not piece.is_from_before_record
            and piece.written_at <= latest_written
            and all(
                moment is None or moment > piece.written_at + self.soon
                for moment in (piece.started_at, piece.ended_at)
            )
        )

    @property
    def late_start_count(self) -> int:
        """
        How many of them were started in the time after.
        """
        return self._late_start_count_among(pieces=self.waiting_pieces)

    def _late_start_count_among(self, *, pieces: tuple[PlannedPiece, ...]) -> int:
        """
        :param pieces: Some of :attr:`waiting_pieces`.
        :return: How many of them were started in the time after.
        """
        return sum(
            piece.started_at is not None
            and piece.started_at <= piece.written_at + self.soon + self.later
            for piece in pieces
        )

    @property
    def dependent_pieces(self) -> tuple[PlannedPiece, ...]:
        """
        Those of them that name another piece that comes before them.
        """
        return tuple(piece for piece in self.waiting_pieces if piece.depends_on_another)

    @property
    def _dependence_text(self) -> str:
        """
        How the share started differs between the pieces that wait for nothing and those
        that wait for another, empty unless there are both.
        """
        dependent = self.dependent_pieces
        free = tuple(
            piece for piece in self.waiting_pieces if not piece.depends_on_another
        )
        if not dependent or not free:
            return ""
        free_share, dependent_share = (
            self._late_start_count_among(pieces=pieces) / len(pieces)
            for pieces in (free, dependent)
        )
        return (
            f": {free_share:.0%} of those that wait for nothing, {dependent_share:.0%} "
            "of those that wait for another piece"
        )

    def finding(self) -> WorkFinding | None:
        case_count = len(self.waiting_pieces)
        if self.late_start_count >= self.most_late_share * case_count:
            return None
        weeks = CountedNoun(count=self.soon // timedelta(weeks=1), singular="week").text
        return WorkFinding(
            id="ideas-that-wait",
            week=self.monday,
            title=f"What is not started within {weeks} seldom starts soon after",
            text=(
                f"Of {case_count} pieces not started within {weeks}, "
                f"{self.late_start_count} began in the next {self.later.days} days"
                f"{self._dependence_text}."
            ),
            evidence=(
                f"{len(self.dependent_pieces)} of the {case_count} name a piece that "
                "comes "
                "first, so waiting is often the plan itself. Nothing here says that an "
                "old idea is a bad one, or what would have begun without the others."
            ),
            basis=self.basis_of(case_count=case_count),
            confidence=FindingConfidence.MEDIUM,
            try_this=(
                "Keep them in the ideas list, where nothing gets lost. When you plan a "
                "week, take from it only what you will start that week."
            ),
        )
