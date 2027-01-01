"""
Which work has to be done before which other work, whoever says so.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from functools import cached_property

from basstler.recommender.extra_work import ExtraWorks
from basstler.recommender.observations import Observations
from basstler.recommender.work_reference import WorkReferenceText

# %% the dependencies


@dataclass(frozen=True, kw_only=True)
class WorkDependencies:
    """
    What each piece of work cannot start before.

    Work is named by its :attr:`~basstler.recommender.private_inputs.HasWorkReference.work_name`.
    """

    observations: Observations
    """
    What the last look saw, with what each plan says its work waits for.
    """

    extra_work: ExtraWorks
    """
    The work no plan holds, with what each piece unblocks.
    """

    put_off_names_by_awaited_name: Mapping[str, tuple[str, ...]] = field(
        default_factory=dict
    )
    """
    The work the owner put off until other work is over, by the name of that other work.
    """

    over_names: frozenset[str] = frozenset()
    """
    The work that needs nothing more.
    """

    @cached_property
    def names_waited_for(self) -> dict[str, tuple[str, ...]]:
        """
        What each piece of work cannot start before, by its name, over or not.
        """
        names: defaultdict[str, tuple[str, ...]] = defaultdict(tuple)
        for observed in self.observations.works:
            for needed in observed.waits_for:
                names[observed.work_name] += (
                    WorkReferenceText().caseless_name_of(reference=needed),
                )
        for extra in self.extra_work.works:
            for waiting in extra.unblocks:
                names[WorkReferenceText().caseless_name_of(reference=waiting)] += (
                    WorkReferenceText().caseless_name_of(reference=extra.reference),
                )
        for put_off_name, awaited_names in self._names_told_by_owner.items():
            names[put_off_name] += awaited_names
        return dict(names)

    @cached_property
    def _names_told_by_owner(self) -> dict[str, tuple[str, ...]]:
        """
        What the owner put each piece of work off for, by its name.
        """
        names: defaultdict[str, tuple[str, ...]] = defaultdict(tuple)
        for awaited_name, put_off_names in self.put_off_names_by_awaited_name.items():
            for put_off_name in put_off_names:
                names[put_off_name] += (awaited_name,)
        return dict(names)

    @cached_property
    def begun_names(self) -> frozenset[str]:
        """
        The work with an open pull request, which waits for nothing its plan names any
        more.
        """
        return frozenset(
            observed.work_name
            for observed in self.observations.works
            if observed.has_open_pull_request
        )

    def is_next(self, *, work_name: str) -> bool:
        """
        :param work_name: A piece of work, its name in lower case.
        :return: Whether it is open and waits for nothing but work under way and what is
            read or decided for it outside the plans.
        """
        if work_name in self.over_names:
            return False
        extra_names = {
            WorkReferenceText().caseless_name_of(reference=extra.reference)
            for extra in self.extra_work.works
        }
        return work_name in self.begun_names or all(
            needed_name in self.over_names
            or needed_name in self.begun_names
            or needed_name in extra_names
            for needed_name in self.names_waited_for.get(work_name, ())
        )

    def steps_to(self, *, work_names: Iterable[str]) -> tuple[str, ...]:
        """
        :param work_names: Some work, what to do first leading.
        :return: It in the same order, each piece directly after what it still waits
            for.
        """
        reached: set[str] = set()
        return tuple(
            step
            for work_name in work_names
            for step in self._steps_up_to(work_name=work_name, reached=reached)
        )

    def _steps_up_to(self, *, work_name: str, reached: set[str]) -> Iterator[str]:
        """
        :param work_name: A piece of work.
        :param reached: The work already among the steps, which this adds to.
        :return: What it still waits for, then itself, without what was reached before.
        """
        if work_name in reached:
            return
        reached.add(work_name)
        needed_names = (
            self._names_told_by_owner.get(work_name, ())
            if work_name in self.begun_names
            else self.names_waited_for.get(work_name, ())
        )
        if work_name not in self.over_names:
            for needed_name in needed_names:
                if needed_name not in self.over_names:
                    yield from self._steps_up_to(work_name=needed_name, reached=reached)
        yield work_name
