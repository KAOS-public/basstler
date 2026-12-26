"""
What a look at the plans, their history and the merged code says about each piece of
work, which the list is made from until the next look.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from functools import cached_property
from typing import Annotated

from pydantic import AfterValidator, AwareDatetime, ConfigDict, Field

from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.priority_policy import (
    FALSE_LEFT_OUT,
    UNSET_LEFT_OUT,
    NamedPolicyEntry,
    PolicySection,
)
from basstler.recommender.priority_issue import PriorityIssue
from basstler.recommender.private_inputs import (
    CalendarDayText,
    HasWorkReference,
    PrivateInputs,
    SetAsideReason,
)
from basstler.github.repository import Repository
from basstler.github.wire_form import RepositoryFullName
from basstler.recommender.seen_pull_request import SeenPullRequest
from basstler.recommender.work_reference import (
    IssueNamedInFile,
    IssueReference,
    WorkNamedInFile,
    WorkReference,
    WorkReferenceText,
)
from basstler.recommender.work_task import TaskKind

# %% one observation


class ObservationCertainty(StrEnum):
    """
    Whether an observation settles the matter or has to be asked about.
    """

    CERTAIN = "certain"
    LIKELY = "likely"


class ObservedEnd(PolicySection):
    """
    A sign that a piece of work is over, or not the owner's to do now.
    """

    state: SetAsideReason
    """
    What became of the work.
    """

    certainty: ObservationCertainty
    """
    Whether the work is left out for it, or the owner is asked.
    """

    proof_text: str
    """
    What shows it, in one sentence.
    """

    seen_at: Annotated[date, CalendarDayText()]
    """
    The first day this proof was seen.
    """

    proof_url: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    Where to see it, ``None`` when it has no page.
    """

    is_landing: Annotated[bool, Field(exclude_if=lambda landed: not landed)] = False
    """
    Whether it shows that the whole of the work was merged where it ends up, rather than
    a part of it, or that something else took its place.
    """

    def is_same_proof_as(self, *, other: ObservedEnd) -> bool:
        """
        :param other: Another sign.
        :return: Whether both say the same but for the day they were seen.
        """
        return (self.state, self.certainty, self.proof_text) == (
            other.state,
            other.certainty,
            other.proof_text,
        )


class DateMeaning(StrEnum):
    """
    What happens on a day a piece of work names.
    """

    DEADLINE = "deadline"
    """
    Others stop waiting for the work.
    """

    OWN_TARGET = "own_target"
    """
    The plan means to have it done by then.
    """

    EVENT = "event"
    """
    Something takes place that the work is for.
    """


class ObservedDate(PolicySection):
    """
    A day a piece of work names, which moves nothing before the owner confirmed it.
    """

    day: Annotated[date, CalendarDayText()]
    """
    The day.
    """

    meaning: DateMeaning
    """
    What happens on it.
    """

    text: str
    """
    The sentence that names it.
    """

    certainty: ObservationCertainty
    """
    Whether a field of the plan holds it, or only a sentence.
    """

    url: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    Where the sentence stands, ``None`` when it has no page.
    """


class ObservedWork(NamedPolicyEntry, HasWorkReference):
    """
    What was seen of one piece of work.
    """

    title: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    What it is, ``None`` for work its plan no longer holds.
    """

    focus_area_name: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    The area its plan labels it with, ``None`` without a label.
    """

    earlier_names: Annotated[
        tuple[WorkNamedInFile, ...], Field(exclude_if=lambda given: not given)
    ] = ()
    """
    What it was called before its plan or its item was renamed.
    """

    is_started: Annotated[bool, Field(exclude_if=lambda given: not given)] = False
    """
    Whether the owner's work on it began: it has a branch, a commit or a pull request.
    """

    started_on: Annotated[date | None, CalendarDayText(), UNSET_LEFT_OUT] = None
    """
    The day of its first commit or of its plan's first record that it began, whichever
    is earlier, ``None`` when nothing says.
    """

    last_real_change: Annotated[date | None, CalendarDayText(), UNSET_LEFT_OUT] = None
    """
    The last day a person changed what it is or its commits, ``None`` when unknown.
    """

    page_url: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    Its place on the plan site, ``None`` when it has none there.
    """

    waits_for: Annotated[
        tuple[WorkNamedInFile, ...], Field(exclude_if=lambda given: not given)
    ] = ()
    """
    The work its plan says it cannot start before, whether or not that is over.
    """

    is_blocked: Annotated[bool, Field(exclude_if=lambda given: not given)] = False
    """
    Whether its plan calls it blocked or records what blocks it.
    """

    size: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    The size bucket its plan estimates, ``None`` without an estimate.
    """

    pull_request: Annotated[SeenPullRequest | None, UNSET_LEFT_OUT] = None
    """
    Its pull request as last read, ``None`` when it has none or it was never read.
    """

    changed_line_count: Annotated[int | None, Field(ge=0), UNSET_LEFT_OUT] = None
    """
    How many lines somebody wrote the pull request that finished it added and deleted,
    ``None`` for unfinished work and when nothing says.
    """

    end: Annotated[ObservedEnd | None, UNSET_LEFT_OUT] = None
    """
    The strongest sign that it is over, ``None`` without any.
    """

    set_aside_on: Annotated[date | None, CalendarDayText(), UNSET_LEFT_OUT] = None
    """
    The first day its plan was seen to defer it or to be handed over, ``None`` while it
    is neither.
    """

    dates: tuple[ObservedDate, ...] = ()
    """
    The days it names, the earliest first.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.work_name

    @property
    def names(self) -> frozenset[str]:
        """
        What a list can have called it: its own name and that of its pull request, in
        lower case.
        """
        if self.pull_request is None:
            return frozenset((self.work_name,))
        return frozenset((self.work_name, self.pull_request.work_name))

    @property
    def has_open_pull_request(self) -> bool:
        """
        Whether a pull request with the work waits to be merged.
        """
        return self.pull_request is not None and self.pull_request.is_open

    @property
    def certain_end(self) -> ObservedEnd | None:
        """
        :attr:`end` when it is certain, else ``None``.
        """
        if self.end is None or self.end.certainty is ObservationCertainty.LIKELY:
            return None
        return self.end


# %% what was read


class RepositoryListing(StrEnum):
    """
    What GitHub lists of a repository, each a source of its own.
    """

    PULL_REQUESTS = "pull requests of"
    ISSUES = "issues of"

    def source_name(self, *, repository: Repository) -> str:
        """
        :param repository: A repository.
        :return: The name of its listing as a source.
        """
        return f"{self} {repository}"


class ObservedSource(NamedPolicyEntry):
    """
    One place observations are read from.
    """

    name: str
    """
    The place, a repository as ``owner/name``.
    """

    read_at: AwareDatetime | None = None
    """
    When it was last read, ``None`` when it never was.
    """

    problem: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    Why it could not be read this time, ``None`` when it was.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.name.casefold()


class PaperDay(PolicySection):
    """
    A day the owner committed to the repository of a paper.
    """

    repository: Annotated[Repository, RepositoryFullName()]
    """
    The repository.
    """

    day: Annotated[date, CalendarDayText()]
    """
    The day.
    """


class SentReview(NamedPolicyEntry):
    """
    What the owner said on one pull request on one day.
    """

    pull_request: IssueNamedInFile
    """
    The pull request.
    """

    day: Annotated[date, CalendarDayText()]
    """
    The day.
    """

    work: Annotated[WorkNamedInFile | None, UNSET_LEFT_OUT] = None
    """
    The plan item it lands, ``None`` when no plan names it.
    """

    title: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    What the pull request is, ``None`` when nothing says.
    """

    focus_area_name: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    The area its plan, or most plans of its repository, serve.
    """

    changed_line_count: Annotated[int | None, Field(ge=0), UNSET_LEFT_OUT] = None
    """
    How many lines somebody wrote it adds and deletes, ``None`` when nothing says.
    """

    covers_newest_commit: Annotated[bool, FALSE_LEFT_OUT] = False
    """
    Whether they reviewed the newest commit as well, so far as anything says.
    """

    @property
    def distinguishing_name(self) -> str:
        return f"{self.work_name} {self.day}"

    @property
    def work_name(self) -> str:
        """
        The work it is about, named in lower case.
        """
        return WorkReferenceText().caseless_name_of(
            reference=self.work or self.pull_request
        )

    @property
    def names(self) -> frozenset[str]:
        """
        What a list can have called the work: :attr:`work_name` and the name of the pull
        request, in lower case.
        """
        return frozenset(
            (
                self.work_name,
                WorkReferenceText().caseless_name_of(reference=self.pull_request),
            )
        )


class Observations(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.OBSERVATIONS.name)
):
    """
    Everything seen at the last look, nothing before the first one.
    """

    made_at: AwareDatetime | None = None
    """
    When the last look was, ``None`` before the first.
    """

    sources: Annotated[
        tuple[ObservedSource, ...],
        AfterValidator(NamedPolicyEntry.refuse_repeated_names),
    ] = ()
    """
    Each place looked at.
    """

    works: Annotated[
        tuple[ObservedWork, ...], AfterValidator(NamedPolicyEntry.refuse_repeated_names)
    ] = ()
    """
    What was seen of each piece of work.
    """

    paper_days: Annotated[
        tuple[PaperDay, ...], Field(exclude_if=lambda given: not given)
    ] = ()
    """
    The days the owner worked on their papers, the earliest first.
    """

    sent_reviews: Annotated[
        tuple[SentReview, ...], Field(exclude_if=lambda given: not given)
    ] = ()
    """
    What they said on pull requests lately, the earliest first.
    """

    waiting_pull_requests: Annotated[
        tuple[SeenPullRequest, ...], Field(exclude_if=lambda given: not given)
    ] = ()
    """
    The open pull requests no plan names that the owner opened or is asked to review.
    """

    merges_by_others: Annotated[
        tuple[SeenPullRequest, ...], Field(exclude_if=lambda given: not given)
    ] = ()
    """
    The pull requests merged lately that no plan names and that hold no commit of
    theirs.
    """

    priority_issues: Annotated[
        tuple[PriorityIssue, ...], Field(exclude_if=lambda given: not given)
    ] = ()
    """
    The open issues that go first.
    """

    @cached_property
    def work_by_name(self) -> dict[str, ObservedWork]:
        """
        Each observed work by its :attr:`~HasWorkReference.work_name`.
        """
        return {work.work_name: work for work in self.works}

    @cached_property
    def names_reviewed(self) -> frozenset[str]:
        """
        What a list can have called each piece of work whose newest commit the owner
        reviewed.
        """
        return frozenset().union(
            *(
                review.names
                for review in self.sent_reviews
                if review.covers_newest_commit
            )
        )

    @property
    def unread_repository_count(self) -> int:
        """
        How many repositories have pull requests or issues the last look could not read.
        """
        return len(
            {
                source.name.split()[-1]
                for source in self.sources
                if source.problem and source.name.startswith(tuple(RepositoryListing))
            }
        )

    def reads_pull_requests_of(self, *, repository: Repository) -> bool:
        """
        :param repository: A repository.
        :return: Whether the last look could read its issues and pull requests.
        """
        name = RepositoryListing.PULL_REQUESTS.source_name(repository=repository)
        source = self.source_by_name.get(name.casefold())
        return source is not None and source.problem is None

    def shows_end_of(self, *, work: WorkReference, task_kind: TaskKind) -> bool:
        """
        :param work: A piece of work.
        :param task_kind: What the owner does with it.
        :return: Whether a look sees when they did it.
        """
        if task_kind.leaves_work_open and task_kind is not TaskKind.REVIEW:
            return False
        if isinstance(work, IssueReference):
            return self.reads_pull_requests_of(repository=work.repository)
        observed = self.work_by_name.get(
            WorkReferenceText().caseless_name_of(reference=work)
        )
        return observed is not None and (
            task_kind is not TaskKind.REVIEW or observed.pull_request is not None
        )

    @cached_property
    def source_by_name(self) -> dict[str, ObservedSource]:
        """
        Each source by its name in lower case.
        """
        return {source.distinguishing_name: source for source in self.sources}
