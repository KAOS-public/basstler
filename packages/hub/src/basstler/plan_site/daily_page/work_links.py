"""
Where the owner can see a piece of work the page names, and how it stands there.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from functools import cached_property
from urllib.parse import urldefrag

from basstler.github.repository import PullRequestReference
from basstler.plan.dependencies import ItemReference
from basstler.plan_site.daily_page.facts import PageFacts, PageSection
from basstler.recommender.observations import ObservationCertainty, ObservedWork
from basstler.recommender.outside_work import OutsideWork, OutsideWorkTask
from basstler.recommender.page_documents import LinkKind, NamedWork, PageLink
from basstler.recommender.page_words import WORDS_BY_LEFT_OUT_REASON
from basstler.recommender.seen_pull_request import SeenPullRequest
from basstler.recommender.wording import PlainDay
from basstler.recommender.work_reference import (
    ExtraWorkReference,
    IssueReference,
    WorkReference,
    WorkReferenceText,
)


@dataclass(frozen=True, kw_only=True)
class WorkLinks:
    """
    The links to every piece of work a morning knows.
    """

    facts: PageFacts
    """
    What the morning knows.
    """

    most_outside_links: int = 5
    """
    The most links shown of one piece of work outside the ranking.
    """

    def links_of(self, *, work: WorkReference) -> tuple[PageLink, ...]:
        """
        :param work: A piece of work.
        :return: Each page that shows it, its plan's before its pull request's.
        """
        return tuple(self._links(work=work))

    def named(self, *, work: WorkReference) -> NamedWork:
        """
        :param work: A piece of work named beside another.
        :return: The first of its links, its title alone when no page shows it.
        """
        return next(self._links(work=work), self.title_of(work=work))

    def links_of_all(
        self, *, works: Iterable[WorkReference], most: int
    ) -> tuple[PageLink, ...]:
        """
        :param works: Pieces of work, the first to show leading.
        :param most: The most to link.
        :return: The first link of each that a page shows.
        """
        links = [link for work in works if (link := next(self._links(work=work), None))]
        return tuple(links[:most])

    # %% one piece of work

    def _links(self, *, work: WorkReference) -> Iterator[PageLink]:
        """
        :param work: A piece of work.
        :return: Each page that shows it.
        """
        task = self.facts.task_of(work=work)
        if task is not None and isinstance(
            task.root_persistent_entity, OutsideWorkTask
        ):
            yield from self._links_of_outside_work(
                work=task.root_persistent_entity.work
            )
            return
        match work:
            case ItemReference():
                yield from self._links_of_item(item=work)
            case IssueReference():
                yield self._link_of_issue(issue=work)
            case ExtraWorkReference():
                yield from self._links_of_extra_work(extra=work)

    def title_of(self, *, work: WorkReference) -> str:
        """
        :param work: A piece of work.
        :return: What it is, its name when nothing says.
        """
        task = self.facts.task_of(work=work)
        if task is not None:
            return task.plain_title
        name = WorkReferenceText().caseless_name_of(reference=work)
        return self.facts.knowledge.title_by_work_name.get(
            name, WorkReferenceText().write(owned=work)
        )

    # %% work outside the ranking

    def _links_of_outside_work(self, *, work: OutsideWork) -> Iterator[PageLink]:
        """
        :param work: A piece of work outside the ranking.
        :return: The first of its links, a pull request read since as it stands now.
        """
        for link in work.links[: self.most_outside_links]:
            seen = self.seen_by_url.get(link.url.lower())
            if seen is not None:
                yield self._link_of_seen(pull_request=seen)
            elif link.title == work.title:
                yield replace(link, title=self.title_of(work=work.work))
            else:
                yield link

    # %% plan items

    def _links_of_item(self, *, item: ItemReference) -> Iterator[PageLink]:
        """
        :param item: A plan item.
        :return: Its place on the plan site, and its pull request.
        """
        task = self.facts.task_of(work=item)
        name = WorkReferenceText().caseless_name_of(reference=item)
        observed = self.facts.knowledge.observations.work_by_name.get(name)
        page_url = None if observed is None else observed.page_url
        if page_url is None and task is not None:
            page_url = task.associated_object.start.url
        if (url := PageSection.shown_url(url=page_url)) is not None:
            state = None if observed is None else self._state_of(observed=observed)
            source = self.facts.knowledge.observations.source_by_name.get(
                item.notes_repository.full_name.casefold()
            )
            yield PageLink(
                kind=LinkKind.PLAN_ITEM,
                title=self.title_of(work=item),
                url=url,
                state=state,
                read_at=None if state is None or source is None else source.read_at,
            )
        if observed is not None and observed.pull_request is not None:
            yield self._link_of_seen(pull_request=observed.pull_request)
        elif task is not None and task.pull_request_url is not None:
            yield PageLink(
                kind=LinkKind.PULL_REQUEST,
                title="Its pull request",
                url=task.pull_request_url,
            )

    def _state_of(self, *, observed: ObservedWork) -> str:
        """
        :param observed: What was seen of a plan item.
        :return: How far it is, in words.
        """
        if observed.end is not None:
            word = WORDS_BY_LEFT_OUT_REASON[observed.end.state]
            if observed.end.certainty is ObservationCertainty.LIKELY:
                return f"maybe {word}"
            return word
        if not observed.is_started:
            return "not begun"
        if observed.started_on is None:
            return "begun"
        started_on = PlainDay(named_day=observed.started_on, day=self.facts.day)
        return f"begun on {started_on.text}"

    # %% pull requests, issues and pages

    @cached_property
    def _seen_by_reference(self) -> dict[PullRequestReference, SeenPullRequest]:
        """
        Each pull request that was read.
        """
        observations = self.facts.knowledge.observations
        seen = (
            *observations.waiting_pull_requests,
            *(
                work.pull_request
                for work in observations.works
                if work.pull_request is not None
            ),
        )
        return {pull_request.reference: pull_request for pull_request in seen}

    @cached_property
    def seen_by_url(self) -> dict[str, SeenPullRequest]:
        """
        Each pull request that was read, under its address in lower case.
        """
        return {
            reference.url.lower(): pull_request
            for reference, pull_request in self._seen_by_reference.items()
        }

    @cached_property
    def _plainly_named(self) -> frozenset[PullRequestReference]:
        """
        The pull requests of work with a title in plain words, which their own titles
        beside it would only repeat in the words of a branch or a plan.
        """
        knowledge = self.facts.knowledge
        return frozenset(
            observed.pull_request.reference
            for name, observed in knowledge.observations.work_by_name.items()
            if observed.pull_request is not None
            and (correction := knowledge.correction_by_work_name.get(name)) is not None
            and correction.plain_title is not None
        )

    def _link_of_seen(self, *, pull_request: SeenPullRequest) -> PageLink:
        """
        :param pull_request: A pull request that was read.
        :return: The way to it.
        """
        number_text = f"Pull request #{pull_request.number}"
        return PageLink(
            kind=LinkKind.PULL_REQUEST,
            title=(
                number_text
                if pull_request.title is None
                or pull_request.reference in self._plainly_named
                else f"{number_text}: {pull_request.title}"
            ),
            url=pull_request.reference.url,
            state=pull_request.state_text_on(day=self.facts.day),
            read_at=pull_request.read_at,
        )

    def _link_of_issue(self, *, issue: IssueReference) -> PageLink:
        """
        :param issue: An issue, or a pull request no plan names.
        :return: The way to it.
        """
        seen = self._seen_by_reference.get(
            PullRequestReference(repository=issue.repository, number=issue.number)
        )
        if seen is not None:
            return self._link_of_seen(pull_request=seen)
        return PageLink(
            kind=LinkKind.ISSUE,
            title=self.title_of(work=issue),
            url=issue.repository.issue_url(number=issue.number),
        )

    def _links_of_extra_work(self, *, extra: ExtraWorkReference) -> Iterator[PageLink]:
        """
        :param extra: Work no plan holds.
        :return: Its prepared summary, then the page it starts on, as the pull request it
            is where one was read.
        """
        task = self.facts.task_of(work=extra)
        if task is None:
            return
        work = task.root_persistent_entity.extra
        summary_url = PageSection.shown_url(url=work.summary_url)
        if summary_url is not None:
            yield PageLink(
                kind=LinkKind.PAGE,
                title=f"Summary: {task.plain_title}",
                url=summary_url,
            )
        url = PageSection.shown_url(url=work.start.url)
        if url is None:
            return
        address = f"{urldefrag(url).url}/"
        for pull_request in self._seen_by_reference.values():
            if address.startswith(f"{pull_request.reference.url}/"):
                yield self._link_of_seen(pull_request=pull_request)
                return
        yield PageLink(kind=LinkKind.PAGE, title=task.plain_title, url=url)
