"""
Lets several workers take the items of a made-up plan on a scratch repository, with real
branches and merges: ``python -m experiments.collision_forecast.trial``.
"""

from __future__ import annotations

import json
import random
import tempfile
from abc import ABC, abstractmethod
from collections.abc import Iterator, Sequence
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from pathlib import Path, PurePosixPath

from basstler.class_property import classproperty
from basstler.git.commands import GitCommandRunner
from basstler.plan.collision_forecast.change_forecast import (
    ChangeForecaster,
    WorkDescription,
)
from basstler.plan.collision_forecast.start_set import StartSetChooser
from basstler.text_file import TextFile

from experiments.collision_forecast.recorded import RecordedFile

MAIN = "main"
"""
The branch the workers merge into, which holds the plan index too.
"""

# %% the made-up plan


@dataclass(frozen=True, kw_only=True)
class TrialItem:
    """
    One item of the made-up plan.
    """

    identifier: str
    """
    Its id.
    """

    changed: tuple[PurePosixPath, ...]
    """
    The files its work really changes.
    """

    named: tuple[PurePosixPath, ...]
    """
    Those of :attr:`changed` its description names.
    """

    duration: int
    """
    How many rounds its work takes.
    """

    @property
    def description(self) -> WorkDescription:
        """
        What the plan says of it.
        """
        return WorkDescription(
            label=self.identifier,
            plan_identifier="trial",
            text=f"Improve {' and '.join(path.as_posix() for path in self.named)}",
        )


@dataclass(frozen=True, kw_only=True)
class TrialPlan:
    """
    The items and the files they are about.
    """

    files: tuple[PurePosixPath, ...]
    """
    The repository's files.
    """

    items: tuple[TrialItem, ...]
    """
    The items, most wanted first.
    """

    @classmethod
    def generate(
        cls,
        *,
        seed: int,
        named_share: float,
        item_count: int = 30,
        file_count: int = 40,
        most_files_changed: int = 4,
        longest_duration: int = 3,
    ) -> TrialPlan:
        """
        :param seed: What decides every random choice.
        :param named_share: How likely a description names a file its work changes.
        :param item_count: How many items there are.
        :param file_count: How many files there are; the first ones are changed most.
        :param most_files_changed: How many files one item changes at most.
        :param longest_duration: How many rounds one item takes at most.
        :return: The plan.
        """
        choices = random.Random(seed)
        files = tuple(
            PurePosixPath(f"area_{number % 8}/part_{number}.txt")
            for number in range(file_count)
        )
        popularity = [1 / (position + 5) for position in range(file_count)]
        items = []
        for number in range(item_count):
            changed = tuple(
                sorted(
                    set(
                        choices.choices(
                            files,
                            weights=popularity,
                            k=choices.randint(1, most_files_changed),
                        )
                    )
                )
            )
            items.append(
                TrialItem(
                    identifier=f"item-{number}",
                    changed=changed,
                    named=tuple(
                        path for path in changed if choices.random() < named_share
                    ),
                    duration=choices.randint(1, longest_duration),
                )
            )
        return cls(files=files, items=tuple(items))


# %% the repository


@dataclass(frozen=True, kw_only=True)
class TrialRepository:
    """
    The scratch repository the workers share.
    """

    git: GitCommandRunner
    """
    The repository, without a working tree in use.
    """

    @classmethod
    def create(cls, *, directory: Path, plan: TrialPlan) -> TrialRepository:
        """
        :param directory: An empty directory.
        :param plan: The plan whose files it holds.
        :return: The repository.
        """
        git = GitCommandRunner(working_directory=directory)
        git.run("init", "-q", f"--initial-branch={MAIN}")
        git.run("config", "user.name", "Trial")
        git.run("config", "user.email", "trial@example.com")
        repository = cls(git=git)
        repository.move(
            branch=MAIN,
            commit=git.commit_files(
                parent=None,
                files={path.as_posix(): f"{path.stem}\n" for path in plan.files},
                message="Start",
            ),
        )
        return repository

    def move(self, *, branch: str, commit: str) -> None:
        """
        :param branch: A branch.
        :param commit: Where to put it.
        """
        self.git.run("update-ref", f"refs/heads/{branch}", commit)

    def do(self, *, work: RunningWork) -> str:
        """
        :param work: Finished work.
        :return: The commit holding it, on top of where it started.
        """
        return self.git.commit_files(
            parent=work.started_from,
            files={
                path.as_posix(): (
                    f"{self.git.file_at(commit=work.started_from, path=path)}\n"
                    f"{work.item.identifier} by {work.worker}"
                )
                for path in work.item.changed
            },
            message=f"Improve {work.item.identifier}",
        )

    def land(self, *, commit: str, item: TrialItem) -> bool:
        """
        :param commit: Finished work.
        :param item: The item it is for.
        :return: Whether it merged into the main branch without a conflict.
        """
        tip = self.git.commit_at(reference=MAIN)
        tree = self.git.automatic_merge_tree(first=tip, second=commit)
        if tree is None:
            return False
        self.move(
            branch=MAIN,
            commit=self.git.run(
                "commit-tree",
                tree,
                "-p",
                tip,
                "-p",
                commit,
                "-m",
                f"Merge pull request #1 from owner/{item.identifier}\n\n"
                f"{item.description.text}",
            ),
        )
        return True


# %% how workers pick


@dataclass(frozen=True, kw_only=True)
class RunningWork:
    """
    An item a worker is on.
    """

    worker: int
    """
    The worker.
    """

    item: TrialItem
    """
    The item.
    """

    started_from: str
    """
    The commit of the main branch it started from.
    """

    ends: int
    """
    The round it is finished in.
    """


@dataclass(frozen=True, kw_only=True)
class Coordination(ABC):
    """
    What a worker looks at before it takes an item.
    """

    @classproperty
    @abstractmethod
    def name(cls) -> str:
        """
        How the report names it.
        """

    @abstractmethod
    def pick(
        self,
        *,
        unlanded: Sequence[TrialItem],
        running: Sequence[RunningWork],
        repository: TrialRepository,
    ) -> TrialItem | None:
        """
        :param unlanded: The items not merged yet, most wanted first.
        :param running: What the workers are on, which a worker may not be able to see.
        :param repository: The repository.
        :return: The item to take, ``None`` to wait a round.
        """


@dataclass(frozen=True, kw_only=True)
class NoCoordination(Coordination):
    """
    Each worker takes one of the most wanted items without knowing of the others.
    """

    @classproperty
    def name(cls) -> str:
        return "no coordination"

    choices: random.Random = field(default_factory=lambda: random.Random(0))
    """
    What decides between the most wanted items.
    """

    def pick(
        self,
        *,
        unlanded: Sequence[TrialItem],
        running: Sequence[RunningWork],
        repository: TrialRepository,
    ) -> TrialItem | None:
        return self.choices.choice(unlanded[:5]) if unlanded else None


@dataclass(frozen=True, kw_only=True)
class Claims(Coordination):
    """
    Each worker takes the most wanted item nobody is on.
    """

    @classproperty
    def name(cls) -> str:
        return "claims"

    def unclaimed(
        self, *, unlanded: Sequence[TrialItem], running: Sequence[RunningWork]
    ) -> list[TrialItem]:
        """
        :param unlanded: The items not merged yet.
        :param running: What the workers are on.
        :return: The items nobody is on.
        """
        claimed = {work.item for work in running}
        return [item for item in unlanded if item not in claimed]

    def pick(
        self,
        *,
        unlanded: Sequence[TrialItem],
        running: Sequence[RunningWork],
        repository: TrialRepository,
    ) -> TrialItem | None:
        return next(iter(self.unclaimed(unlanded=unlanded, running=running)), None)


@dataclass(frozen=True, kw_only=True)
class ClaimsWithForecast(Claims):
    """
    Each worker takes the most wanted item nobody is on that probably collides with
    nothing running.
    """

    @classproperty
    def name(cls) -> str:
        return "claims and forecast"

    def pick(
        self,
        *,
        unlanded: Sequence[TrialItem],
        running: Sequence[RunningWork],
        repository: TrialRepository,
    ) -> TrialItem | None:
        unclaimed = self.unclaimed(unlanded=unlanded, running=running)
        tip = repository.git.commit_at(reference=MAIN)
        forecaster = ChangeForecaster.at(
            main_commit=tip, notes_commit=tip, git=repository.git
        )
        chosen = (
            StartSetChooser()
            .choose(
                candidates=[
                    forecaster.forecast(work=item.description) for item in unclaimed
                ],
                running=[
                    forecaster.forecast(work=work.item.description) for work in running
                ],
                count=1,
            )
            .chosen
        )
        labels = {forecast.work.label for forecast in chosen}
        return next((item for item in unclaimed if item.identifier in labels), None)


# %% running it


class Outcome(StrEnum):
    """
    What became of a finished piece of work.
    """

    LANDED = "landed"
    """
    It merged.
    """

    DUPLICATED = "duplicated"
    """
    Its item had landed from another worker already.
    """

    COLLIDED = "collided"
    """
    It conflicted with what landed since it started, and is done again.
    """


@dataclass(frozen=True, kw_only=True)
class TrialResult:
    """
    How one run of the workers went.
    """

    coordination: str
    """
    What the workers looked at.
    """

    named_share: float
    """
    How likely a description named a file its work changes.
    """

    seed: int
    """
    What decided the random choices.
    """

    rounds: int
    """
    How many rounds passed until every item had landed.
    """

    landed: int
    """
    How many pieces of work merged.
    """

    duplicated: int
    """
    How many were for an item landed already.
    """

    collided: int
    """
    How many conflicted.
    """


def run_trial(
    *,
    coordination: Coordination,
    named_share: float,
    seed: int,
    worker_count: int = 5,
) -> TrialResult:
    """
    :param coordination: What the workers look at.
    :param named_share: How likely a description names a file its work changes.
    :param seed: What decides the random choices.
    :param worker_count: How many workers there are.
    :return: How it went.
    """
    plan = TrialPlan.generate(seed=seed, named_share=named_share)
    with tempfile.TemporaryDirectory() as directory:
        repository = TrialRepository.create(directory=Path(directory), plan=plan)
        unlanded = list(plan.items)
        running: list[RunningWork] = []
        outcomes: list[Outcome] = []
        current_round = 0
        while unlanded:
            for work in [work for work in running if work.ends == current_round]:
                running.remove(work)
                outcomes.append(finish(work=work, unlanded=unlanded, on=repository))
            busy = {work.worker for work in running}
            for worker in range(worker_count):
                if worker in busy:
                    continue
                item = coordination.pick(
                    unlanded=unlanded, running=running, repository=repository
                )
                if item is None:
                    continue
                running.append(
                    RunningWork(
                        worker=worker,
                        item=item,
                        started_from=repository.git.commit_at(reference=MAIN),
                        ends=current_round + item.duration,
                    )
                )
            current_round += 1
    return TrialResult(
        coordination=coordination.name,
        named_share=named_share,
        seed=seed,
        rounds=current_round - 1,
        landed=outcomes.count(Outcome.LANDED),
        duplicated=outcomes.count(Outcome.DUPLICATED),
        collided=outcomes.count(Outcome.COLLIDED),
    )


def finish(
    *, work: RunningWork, unlanded: list[TrialItem], on: TrialRepository
) -> Outcome:
    """
    :param work: Work whose last round is over.
    :param unlanded: The items not merged yet, which loses the item when it merges.
    :param on: The repository.
    :return: What became of the work.
    """
    if work.item not in unlanded:
        return Outcome.DUPLICATED
    if not on.land(commit=on.do(work=work), item=work.item):
        return Outcome.COLLIDED
    unlanded.remove(work.item)
    return Outcome.LANDED


def every_run() -> Iterator[TrialResult]:
    """
    :return: Every way of coordinating, for clear and for vague descriptions, on five
        plans each.
    """
    for named_share in (1.0, 0.6, 0.2):
        for seed in range(5):
            for coordination in (
                NoCoordination(choices=random.Random(seed)),
                Claims(),
                ClaimsWithForecast(),
            ):
                yield run_trial(
                    coordination=coordination, named_share=named_share, seed=seed
                )


if __name__ == "__main__":
    results = list(every_run())
    TextFile(path=RecordedFile.TRIAL).write(
        text=json.dumps([asdict(result) for result in results], indent=1) + "\n"
    )
    for named_share, name in dict.fromkeys(
        (result.named_share, result.coordination) for result in results
    ):
        runs = [
            result
            for result in results
            if (result.named_share, result.coordination) == (named_share, name)
        ]
        print(
            f"{named_share:.0%} of the files named, {name:20} "
            f"landed {sum(run.landed for run in runs):3} "
            f"duplicated {sum(run.duplicated for run in runs):3} "
            f"collided {sum(run.collided for run in runs):3} "
            f"rounds {sum(run.rounds for run in runs):3}"
        )
