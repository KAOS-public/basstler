"""
Finding the work the owner means when they put work off until something else happened.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from functools import cached_property

from basstler.github.repository import IssueReference, Repository
from basstler.plan.dependencies import ItemReference
from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.seen_pull_request import SeenPullRequest
from basstler.recommender.snoozed_work import (
    ReturnCondition,
    ReturnEvent,
    SnoozedWork,
)
from basstler.recommender.work_reference import WorkReference, WorkReferenceText

WORD_EDGES = ".,;:!?()[]{}'\"\u201c\u201d\u2018\u2019"
"""
What stands around a word and is no part of it.
"""

PULL_REQUEST_MARK = "#"
"""
What a sentence writes before a pull request's number.
"""


@dataclass(frozen=True, kw_only=True)
class AwaitedCandidate:
    """
    A piece of work a sentence may mean.
    """

    work: WorkReference
    """
    The work.
    """

    title: str
    """
    What it is.
    """

    pull_request: SeenPullRequest | None
    """
    Its pull request, ``None`` without one.
    """

    last_change: date
    """
    The last day somebody changed it.
    """

    @property
    def words(self) -> frozenset[str]:
        """
        The words of its title and of its name in its plan.
        """
        names: tuple[str, ...] = (self.title,)
        if isinstance(self.work, ItemReference):
            names = (self.title, self.work.plan_id, self.work.item_identifier)
        return SentenceWords(sentence=" ".join(names).replace("-", " ")).words

    @property
    def is_open_pull_request(self) -> bool:
        """
        Whether its pull request waits to be merged.
        """
        return self.pull_request is not None and self.pull_request.is_open

    @property
    def condition(self) -> ReturnCondition:
        """
        That it is over: merged where a pull request holds it, else done.
        """
        if not self.is_open_pull_request:
            return ReturnCondition(work=self.work, event=ReturnEvent.DONE)
        return ReturnCondition(
            work=self.work,
            pull_request_number=self.pull_request.number,
            event=ReturnEvent.MERGED,
        )


@dataclass(frozen=True, kw_only=True)
class SentenceWords:
    """
    What a sentence of the owner is made of.
    """

    sentence: str
    """
    The sentence.
    """

    fewest_letters: int = 3
    """
    How many letters a word has at least that can name work.
    """

    @cached_property
    def _tokens(self) -> tuple[str, ...]:
        """
        Each word in lower case, a link to a pull request as its number.
        """
        written = self.sentence.casefold().replace("/pull/", f" {PULL_REQUEST_MARK}")
        return tuple(token.strip(WORD_EDGES) for token in written.split())

    @property
    def pull_request_numbers(self) -> tuple[int, ...]:
        """
        The number of each pull request it names.
        """
        return tuple(
            int(token.removeprefix(PULL_REQUEST_MARK))
            for token in self._tokens
            if token.startswith(PULL_REQUEST_MARK)
            and token.removeprefix(PULL_REQUEST_MARK).isdecimal()
        )

    @property
    def words(self) -> frozenset[str]:
        """
        Each word long enough to name work.
        """
        return frozenset(
            token for token in self._tokens if len(token) >= self.fewest_letters
        )


@dataclass(frozen=True, kw_only=True)
class AwaitedWorkFinder:
    """
    What the owner most likely waits for, only ever proposed to them.
    """

    knowledge: OwnerKnowledge
    """
    What the private inputs say.
    """

    least_share_of_words: float = 0.25
    """
    How much of the weight of a sentence's known words one piece of work has to hold.
    """

    fewest_words: int = 2
    """
    How many words of the sentence it has to hold at least.
    """

    def proposal_for(self, *, put_off: SnoozedWork) -> ReturnCondition | None:
        """
        :param put_off: Work put off until something else happened.
        :return: That the open work its sentence means is over: the one whose pull
            request it numbers, else the one that shares most of its rare words;
            ``None`` when nothing fits well enough.
        """
        candidates = [
            candidate
            for candidate in self._candidates
            if WorkReferenceText().caseless_name_of(reference=candidate.work)
            != put_off.work_name
        ]
        sentence = SentenceWords(sentence=put_off.waits_for or "")
        for number in sentence.pull_request_numbers:
            for candidate in candidates:
                if (
                    candidate.is_open_pull_request
                    and candidate.pull_request.number == number
                    and self._repository_of(work=candidate.work)
                    in (None, self._repository_of(work=put_off.work))
                ):
                    return candidate.condition
        best = self._best_match(candidates=candidates, words=sentence.words)
        return None if best is None else best.condition

    @staticmethod
    def _repository_of(*, work: WorkReference) -> Repository | None:
        """
        :param work: A piece of work.
        :return: The repository it is in, ``None`` when no repository holds it.
        """
        match work:
            case ItemReference():
                return work.notes_repository
            case IssueReference():
                return work.repository
        return None

    def _best_match(
        self, *, candidates: list[AwaitedCandidate], words: frozenset[str]
    ) -> AwaitedCandidate | None:
        """
        :param candidates: The open work.
        :param words: The words of a sentence.
        :return: The work that holds most of the weight of those words, a word weighing
            less the more work has it; ``None`` when none holds enough. Of two alike the
            one with an open pull request comes first, then the latest changed.
        """
        shared_words = {
            place: words & candidate.words for place, candidate in enumerate(candidates)
        }
        count_by_word = Counter(
            word for shared in shared_words.values() for word in shared
        )
        whole_weight = sum(1 / count for count in count_by_word.values())
        weights = {
            place: sum(1 / count_by_word[word] for word in shared)
            for place, shared in shared_words.items()
            if len(shared) >= self.fewest_words
        }
        if not weights:
            return None
        best = max(
            weights,
            key=lambda place: (
                weights[place],
                candidates[place].is_open_pull_request,
                candidates[place].last_change,
            ),
        )
        if weights[best] < self.least_share_of_words * whole_weight:
            return None
        return candidates[best]

    @cached_property
    def _candidates(self) -> tuple[AwaitedCandidate, ...]:
        """
        All the work not known to be over.
        """
        return tuple(self._open_candidates())

    def _open_candidates(self) -> Iterator[AwaitedCandidate]:
        """
        :return: Each piece of open work the last look saw, and each open pull request
            no plan names.
        """
        for work_name, observed in self.knowledge.observations.work_by_name.items():
            if self.knowledge.is_over(work_name=work_name):
                continue
            yield AwaitedCandidate(
                work=observed.work,
                title=observed.title or "",
                pull_request=observed.pull_request,
                last_change=observed.last_real_change or date.min,
            )
        for pull_request in self.knowledge.observations.waiting_pull_requests:
            yield AwaitedCandidate(
                work=IssueReference(
                    repository=pull_request.repository, number=pull_request.number
                ),
                title=pull_request.title or "",
                pull_request=pull_request,
                last_change=pull_request.read_at.date(),
            )
