"""
Measures the forecast and the simple rules on the recorded history:
``python -m experiments.collision_forecast.measure <clone> tune`` chooses the settings on
the older pull requests, ``... test`` tries them on the newest ones.
"""

from __future__ import annotations

import json
import random
import sys
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator, Sequence
from dataclasses import asdict, dataclass, field, replace
from enum import StrEnum
from functools import cached_property
from itertools import combinations, product
from pathlib import Path, PurePosixPath
from statistics import mean

from basstler.class_property import classproperty
from basstler.git.commands import GitCommandRunner
from basstler.json_model import ValidatedJSONModel
from basstler.plan.collision_forecast.change_forecast import (
    ChangeForecast,
    ChangeForecaster,
    ChangeSigns,
    ForecastWeights,
    WorkDescription,
)
from basstler.plan.collision_forecast.repository_files import RepositoryFiles
from basstler.plan.collision_forecast.start_set import StartSetChooser
from basstler.plan.collision_forecast.wording import Wording
from basstler.text_file import TextFile

from experiments.collision_forecast.recorded import (
    ConcurrentPair,
    ForecastPullRequest,
    RecordedFile,
    RecordedHistory,
)

TUNING_SHARE = 0.7
"""
The share of the pull requests, oldest first, the settings are chosen on.
"""

WORKER_COUNT = 5
"""
How many pull requests are worked on at once.
"""

POOL_SIZE = 10
"""
How many pull requests a method chooses from.
"""

LEAST_SEATS_KEPT = 0.8
"""
The share of the parallel work that has to stay, as the hypothesis states it.
"""

LEAST_CLEAR_SHARE = 1 / 3
"""
A name that stands for more files than three names none of them clearly.
"""

# %% what counts as a collision


class CollisionKind(StrEnum):
    """
    The ways of telling whether two pull requests collided.
    """

    TEXT_CONFLICT = "text conflict"
    """
    Git cannot merge the two heads.
    """

    BY_THE_PAIR_ALONE = "text conflict by the pair alone"
    """
    Git cannot merge them, and no third pull request explains it.
    """

    SAME_DEFINITION = "same definition"
    """
    Both change one function, method or class body.
    """

    def happened(self, *, pair: ConcurrentPair) -> bool | None:
        """
        :param pair: Two pull requests.
        :return: Whether they collided in this way, ``None`` when it is not known.
        """
        match self:
            case CollisionKind.TEXT_CONFLICT:
                return pair.has_text_conflict
            case CollisionKind.BY_THE_PAIR_ALONE:
                return (
                    None
                    if pair.has_text_conflict is None
                    else bool(pair.paths_conflicting_by_the_pair_alone)
                )
            case CollisionKind.SAME_DEFINITION:
                return bool(pair.shared_definitions)


# %% the recorded work, forecast


@dataclass(frozen=True)
class ForecastWork:
    """
    A recorded pull request with what pointed to its files before it started.
    """

    recorded: ForecastPullRequest
    """
    The pull request.
    """

    files: RepositoryFiles
    """
    The files of the main branch when it started.
    """

    signs: ChangeSigns
    """
    What pointed to each file.
    """

    named_packages: frozenset[str]
    """
    The packages its description names.
    """

    @classmethod
    def of(
        cls, *, recorded: ForecastPullRequest, git: GitCommandRunner
    ) -> ForecastWork:
        """
        :param recorded: A pull request.
        :param git: A clone holding the history.
        :return: Its work, read from nothing later than its start.
        """
        forecaster = ChangeForecaster.at(
            main_commit=recorded.main_commit,
            notes_commit=recorded.item.notes_commit,
            git=git,
        )
        text = f"{recorded.item.title}\n{recorded.item.notes}"
        packages = (
            {package_of(path=path) for path in forecaster.files.named_by(name=name)}
            for name in Wording(text=text).code_names
        )
        return cls(
            recorded=recorded,
            files=forecaster.files,
            signs=forecaster.signs(
                work=WorkDescription(
                    label=f"#{recorded.number}",
                    plan_identifier=recorded.item.plan_identifier,
                    text=text,
                )
            ),
            named_packages=frozenset(
                package
                for found in packages
                if len(found) == 1
                for package in found
                if package is not None
            ),
        )

    @cached_property
    def changed_before(self) -> frozenset[PurePosixPath]:
        """
        The files it changed that existed when it started.
        """
        return self.files.paths & set(map(PurePosixPath, self.recorded.changed_paths))

    @property
    def clearly_named(self) -> frozenset[PurePosixPath]:
        """
        The files its description names by a name no more than a few files share.
        """
        return frozenset(
            path
            for path, share in self.signs.named.items()
            if share >= LEAST_CLEAR_SHARE
        )

    def share_changed_of_likeliest(
        self, *, weights: ForecastWeights, count: int = 10
    ) -> float:
        """
        :param weights: How much each sign is believed.
        :param count: How many of the likeliest files to look at.
        :return: The share of them it changed.
        """
        likelihoods = self.signs.forecast(weights=weights).likelihoods
        likeliest = sorted(likelihoods, key=lambda path: (-likelihoods[path], path))[
            :count
        ]
        return len(self.changed_before & set(likeliest)) / count


def package_of(*, path: PurePosixPath) -> str | None:
    """
    :param path: A file of the repository.
    :return: The distribution holding it, or before there were several the subpackage;
        ``None`` for a file in neither.
    """
    match path.parts:
        case ("packages", distribution, *_):
            return distribution
        case ("src", "basstler", package, _, *_):
            return package
        case _:
            return None


@dataclass(frozen=True)
class History:
    """
    The recorded history with every pull request forecast.
    """

    recorded: RecordedHistory
    """
    The history.
    """

    work_by_number: dict[int, ForecastWork]
    """
    Each forecast pull request by its number.
    """

    @classmethod
    def read(cls, *, git: GitCommandRunner) -> History:
        """
        :param git: A clone holding the history.
        :return: The recorded history, forecast.
        """
        recorded = RecordedHistory.from_json(
            data=json.loads(TextFile(path=RecordedFile.HISTORY).read())
        )
        return cls(
            recorded=recorded,
            work_by_number={
                pull_request.number: ForecastWork.of(recorded=pull_request, git=git)
                for pull_request in recorded.pull_requests
            },
        )

    @cached_property
    def first_test_position(self) -> int:
        """
        The position of the first pull request of the test, by start.
        """
        return round(len(self.recorded.pull_requests) * TUNING_SHARE)

    def period(self, *, is_test: bool) -> Period:
        """
        :param is_test: Whether the newest pull requests are asked for.
        :return: The pull requests that started in that part of the history.
        """
        pull_requests = self.recorded.pull_requests
        started = (
            pull_requests[self.first_test_position :]
            if is_test
            else pull_requests[: self.first_test_position]
        )
        numbers = {pull_request.number for pull_request in started}
        return Period(
            started=started,
            pull_requests=pull_requests,
            pairs=[
                pair for pair in self.recorded.pairs if pair.later_number in numbers
            ],
            pairs_by_numbers={
                frozenset((pair.earlier_number, pair.later_number)): pair
                for pair in self.recorded.pairs
            },
        )


@dataclass(frozen=True)
class Period:
    """
    The pull requests that started in one part of the history.
    """

    started: Sequence[ForecastPullRequest]
    """
    Those pull requests, by start.
    """

    pull_requests: Sequence[ForecastPullRequest]
    """
    Every pull request, by start.
    """

    pairs: Sequence[ConcurrentPair]
    """
    The pairs whose later pull request started in it.
    """

    pairs_by_numbers: dict[frozenset[int], ConcurrentPair]
    """
    Every pair by the numbers of its two pull requests.
    """

    def running_at_each_start(self, *, count: int) -> Iterator[list[int]]:
        """
        :param count: How many pull requests to name at most.
        :return: For each start in it, the newest pull requests open then, the one
            starting first.
        """
        for position, starting in enumerate(self.pull_requests):
            if starting not in self.started:
                continue
            yield [
                other.number
                for other in reversed(self.pull_requests[: position + 1])
                if other.end > starting.start
            ][:count]


# %% the methods compared


@dataclass(frozen=True, kw_only=True)
class Method(ABC):
    """
    A way of telling before the work which pairs will collide.
    """

    @classproperty
    @abstractmethod
    def name(cls) -> str:
        """
        How the report names it.
        """

    @abstractmethod
    def warns(self, *, pair: ConcurrentPair) -> bool:
        """
        :param pair: Two pull requests.
        :return: Whether the two should not run side by side.
        """


@dataclass(frozen=True, kw_only=True)
class AllowEverything(Method):
    """
    Never warns.
    """

    @classproperty
    def name(cls) -> str:
        return "allow everything"

    def warns(self, *, pair: ConcurrentPair) -> bool:
        return False


@dataclass(frozen=True, kw_only=True)
class HasHistory:
    """
    A method that reads the recorded work.
    """

    history: History = field(repr=False)
    """
    The history.
    """

    def works(self, *, pair: ConcurrentPair) -> tuple[ForecastWork, ForecastWork]:
        """
        :param pair: Two pull requests.
        :return: The work of the earlier one and of the later one.
        """
        by_number = self.history.work_by_number
        return by_number[pair.earlier_number], by_number[pair.later_number]


@dataclass(frozen=True, kw_only=True)
class NeverSamePlan(HasHistory, Method):
    """
    Warns of two items of one plan.
    """

    @classproperty
    def name(cls) -> str:
        return "never two items of one plan"

    def warns(self, *, pair: ConcurrentPair) -> bool:
        earlier, later = self.works(pair=pair)
        return (
            earlier.recorded.item.plan_identifier == later.recorded.item.plan_identifier
        )


@dataclass(frozen=True, kw_only=True)
class NeverSamePackage(HasHistory, Method):
    """
    Warns of two items naming the same package.
    """

    @classproperty
    def name(cls) -> str:
        return "never two items naming one package"

    def warns(self, *, pair: ConcurrentPair) -> bool:
        earlier, later = self.works(pair=pair)
        return bool(earlier.named_packages & later.named_packages)


@dataclass(frozen=True, kw_only=True)
class BlindWarnings(Method):
    """
    Warns of pairs drawn at random, which shows what choosing less work alone does.
    """

    share: float
    """
    The share of the pairs it warns of.
    """

    seed: int
    """
    What decides which pairs.
    """

    @classproperty
    def name(cls) -> str:
        return "blind warnings"

    def warns(self, *, pair: ConcurrentPair) -> bool:
        draw = random.Random(f"{self.seed} {pair.earlier_number} {pair.later_number}")
        return draw.random() < self.share


@dataclass(frozen=True, kw_only=True)
class Forecast(HasHistory, Method):
    """
    Warns when the forecasts of the two descriptions meet in too many files.
    """

    weights: ForecastWeights
    """
    How much each sign is believed.
    """

    highest_risk: float
    """
    The highest risk it does not warn of.
    """

    @classproperty
    def name(cls) -> str:
        return "forecast from descriptions"

    risks: dict[tuple[int, int], float] = field(default_factory=dict, repr=False)
    """
    The risk of each pair calculated so far, by its two numbers.
    """

    def warns(self, *, pair: ConcurrentPair) -> bool:
        return self.risk(pair=pair) > self.highest_risk

    def risk(self, *, pair: ConcurrentPair) -> float:
        """
        :param pair: Two pull requests.
        :return: How likely they collide.
        """
        numbers = (pair.earlier_number, pair.later_number)
        if numbers not in self.risks:
            earlier, later = self.works(pair=pair)
            self.risks[numbers] = self.earlier_forecast(
                pair=pair, earlier=earlier, later=later
            ).collision_risk(other=later.signs.forecast(weights=self.weights))
        return self.risks[numbers]

    def earlier_forecast(
        self, *, pair: ConcurrentPair, earlier: ForecastWork, later: ForecastWork
    ) -> ChangeForecast:
        """
        :param pair: Two pull requests.
        :param earlier: The work of the earlier one.
        :param later: The work of the later one.
        :return: What the earlier one is expected to change when the later one starts.
        """
        return earlier.signs.forecast(weights=self.weights).moved_into(
            files=later.files
        )


@dataclass(frozen=True, kw_only=True)
class ForecastWithBranches(Forecast):
    """
    :class:`Forecast`, with the files the earlier one's branch had changed by then known.
    """

    @classproperty
    def name(cls) -> str:
        return "forecast with branches"

    def earlier_forecast(
        self, *, pair: ConcurrentPair, earlier: ForecastWork, later: ForecastWork
    ) -> ChangeForecast:
        return (
            super()
            .earlier_forecast(pair=pair, earlier=earlier, later=later)
            .with_changed(
                paths=map(
                    PurePosixPath,
                    earlier.recorded.paths_changed_before(moment=later.recorded.start),
                )
            )
        )


# %% measuring


@dataclass(frozen=True, kw_only=True)
class ParallelWork:
    """
    How much work a method starts side by side, and how much of it collides.
    """

    seats: int
    """
    How many pull requests it started, over all the moments looked at.
    """

    seats_of_allowing_everything: int
    """
    How many of them allowing everything starts.
    """

    collisions: int
    """
    How many pairs among the started ones collided.
    """

    collisions_of_allowing_everything: int
    """
    How many collided when everything was allowed.
    """

    @property
    def seats_kept(self) -> float:
        """
        The share of the parallel work that stays.
        """
        return self.seats / self.seats_of_allowing_everything

    @property
    def collisions_left(self) -> float:
        """
        The share of the collisions that stays.
        """
        return self.collisions / self.collisions_of_allowing_everything

    def to_json(self) -> dict[str, object]:
        """
        :return: The counts with the shares calculated from them.
        """
        return {
            **asdict(self),
            "seats_kept": self.seats_kept,
            "collisions_left": self.collisions_left,
        }

    @property
    def summary(self) -> str:
        """
        The two shares for a person.
        """
        return (
            f"seats kept {self.seats_kept:.0%}, collisions left "
            f"{self.collisions_left:.0%} ({self.collisions} of "
            f"{self.collisions_of_allowing_everything})"
        )


@dataclass(frozen=True, kw_only=True)
class MethodResult:
    """
    What one method reached against one kind of collision.
    """

    method: str
    """
    The method's name.
    """

    collision: CollisionKind
    """
    What counted as a collision.
    """

    pairs: int
    """
    How many pairs were judged.
    """

    collided: int
    """
    How many of them collided.
    """

    warned: int
    """
    How many of them it warned of.
    """

    warned_and_collided: int
    """
    How many of its warnings were right.
    """

    five_workers: ParallelWork
    """
    Choosing five pull requests out of the pool.
    """

    one_at_a_time: ParallelWork
    """
    Letting each start or wait beside the four newest running ones.
    """

    @property
    def precision(self) -> float:
        """
        The share of its warnings that were right.
        """
        return self.warned_and_collided / self.warned

    @property
    def recall(self) -> float:
        """
        The share of the collisions it warned of.
        """
        return self.warned_and_collided / self.collided

    def to_json(self) -> dict[str, object]:
        """
        :return: The counts with the shares calculated from them.
        """
        return {
            **asdict(self),
            "precision": self.precision if self.warned else None,
            "recall": self.recall,
            "five_workers": self.five_workers.to_json(),
            "one_at_a_time": self.one_at_a_time.to_json(),
        }

    @property
    def summary(self) -> str:
        """
        One line for a person.
        """
        precision = f"{self.precision:.0%}" if self.warned else "-"
        return (
            f"{self.collision:32} {self.method:36} collided {self.collided}/"
            f"{self.pairs} warned {self.warned} precision {precision} "
            f"recall {self.recall:.0%} | five workers: {self.five_workers.summary}"
            f" | one at a time: {self.one_at_a_time.summary}"
        )


@dataclass(frozen=True)
class Measurement:
    """
    Tries methods on one part of the history.
    """

    period: Period
    """
    The pull requests tried on.
    """

    collision: CollisionKind
    """
    What counts as a collision.
    """

    def collide(self, *, first: int, second: int) -> bool:
        """
        :param first: The number of a pull request.
        :param second: The number of another one.
        :return: Whether they are known to have collided.
        """
        pair = self.period.pairs_by_numbers.get(frozenset((first, second)))
        return pair is not None and bool(self.collision.happened(pair=pair))

    def warns(self, *, method: Method, first: int, second: int) -> bool:
        """
        :param method: A method.
        :param first: The number of a pull request.
        :param second: The number of another one.
        :return: Whether the method keeps the two apart.
        """
        pair = self.period.pairs_by_numbers.get(frozenset((first, second)))
        return pair is not None and method.warns(pair=pair)

    def result(self, *, method: Method) -> MethodResult:
        """
        :param method: A method.
        :return: What it reaches.
        """
        judged = [
            (method.warns(pair=pair), self.collision.happened(pair=pair))
            for pair in self.period.pairs
            if self.collision.happened(pair=pair) is not None
        ]
        return MethodResult(
            method=method.name,
            collision=self.collision,
            pairs=len(judged),
            collided=sum(collided for _, collided in judged),
            warned=sum(warned for warned, _ in judged),
            warned_and_collided=sum(warned and collided for warned, collided in judged),
            five_workers=self.five_workers(method=method),
            one_at_a_time=self.one_at_a_time(method=method),
        )

    def five_workers(self, *, method: Method) -> ParallelWork:
        """
        :param method: A method.
        :return: What it reaches when it chooses the work of five workers from a pool.
        """
        pools = list(self.period.running_at_each_start(count=POOL_SIZE))
        chosen = [self.choose(method=method, pool=pool) for pool in pools]
        everything = [pool[:WORKER_COUNT] for pool in pools]
        return ParallelWork(
            seats=sum(map(len, chosen)),
            seats_of_allowing_everything=sum(map(len, everything)),
            collisions=sum(map(self.count_collisions, chosen)),
            collisions_of_allowing_everything=sum(
                map(self.count_collisions, everything)
            ),
        )

    def choose(self, *, method: Method, pool: list[int]) -> list[int]:
        """
        :param method: A method.
        :param pool: The pull requests to choose from, most wanted first.
        :return: The largest choice in which the method warns of no pair.
        """
        positions = StartSetChooser().largest_compatible(
            offered=range(len(pool)),
            compatible={
                position: {
                    other
                    for other in range(position + 1, len(pool))
                    if not self.warns(
                        method=method, first=pool[position], second=pool[other]
                    )
                }
                for position in range(len(pool))
            },
            count=WORKER_COUNT,
        )
        return [pool[position] for position in positions]

    def count_collisions(self, numbers: Sequence[int]) -> int:
        """
        :param numbers: Pull requests worked on side by side.
        :return: How many pairs of them collided.
        """
        return sum(
            self.collide(first=first, second=second)
            for first, second in combinations(numbers, 2)
        )

    def one_at_a_time(self, *, method: Method) -> ParallelWork:
        """
        :param method: A method.
        :return: What it reaches when each start is let go or made to wait.
        """
        starts = [
            (starting, running)
            for starting, *running in self.period.running_at_each_start(
                count=WORKER_COUNT
            )
        ]
        let_go = [
            (starting, running)
            for starting, running in starts
            if not any(
                self.warns(method=method, first=starting, second=other)
                for other in running
            )
        ]
        return ParallelWork(
            seats=len(let_go),
            seats_of_allowing_everything=len(starts),
            collisions=self.count_collisions_at(starts=let_go),
            collisions_of_allowing_everything=self.count_collisions_at(starts=starts),
        )

    def count_collisions_at(self, *, starts: list[tuple[int, list[int]]]) -> int:
        """
        :param starts: Pull requests let go, each with those running beside it.
        :return: How many pairs collided.
        """
        return sum(
            self.collide(first=starting, second=other)
            for starting, running in starts
            for other in running
        )


@dataclass(frozen=True, kw_only=True)
class BlindResult:
    """
    What :class:`BlindWarnings` reaches on average with five workers.
    """

    warned_share: float
    """
    The share of the pairs it warned of.
    """

    seats_kept: float
    """
    The share of the parallel work it kept.
    """

    collisions_left: float
    """
    The share of the collisions it left.
    """

    @classmethod
    def of(
        cls, *, measurement: Measurement, warned_share: float, draws: int = 20
    ) -> BlindResult:
        """
        :param measurement: The pull requests to try it on.
        :param warned_share: The share of the pairs to warn of.
        :param draws: How many random draws are averaged.
        :return: The averages.
        """
        works = [
            measurement.five_workers(
                method=BlindWarnings(share=warned_share, seed=seed)
            )
            for seed in range(draws)
        ]
        return cls(
            warned_share=warned_share,
            seats_kept=mean(work.seats_kept for work in works),
            collisions_left=mean(work.collisions_left for work in works),
        )


# %% how good the forecast of files is


@dataclass(frozen=True, kw_only=True)
class FileForecastResult:
    """
    How well the descriptions tell which files a pull request changes, averaged over the
    pull requests that change files the main branch held when they started.
    """

    pull_requests: int
    """
    How many pull requests were judged.
    """

    new_files: float
    """
    The share of the changed files that did not exist yet, which no forecast can name.
    """

    named: float
    """
    The share of the changed files that existed which the description names clearly.
    """

    among_likeliest: float
    """
    The share of the ten likeliest files that were changed.
    """

    among_most_changed: float
    """
    The same share when the ten files changed most often lately are named instead.
    """

    @classmethod
    def of(
        cls, *, period: Period, history: History, weights: ForecastWeights
    ) -> FileForecastResult:
        """
        :param period: The pull requests to judge.
        :param history: The history they are part of.
        :param weights: How much each sign is believed.
        :return: The averages.
        """
        works = [
            work
            for recorded in period.started
            if (work := history.work_by_number[recorded.number]).changed_before
        ]
        only_often = ForecastWeights(
            named=0,
            changed_with_named=0,
            similar=0,
            same_plan=0,
            often_changed=1,
        )
        return cls(
            pull_requests=len(works),
            new_files=mean(
                1 - len(work.changed_before) / len(work.recorded.changed_paths)
                for work in works
            ),
            named=mean(
                len(work.changed_before & work.clearly_named) / len(work.changed_before)
                for work in works
            ),
            among_likeliest=mean(
                work.share_changed_of_likeliest(weights=weights) for work in works
            ),
            among_most_changed=mean(
                work.share_changed_of_likeliest(weights=only_often) for work in works
            ),
        )


# %% choosing the settings


class ChosenSetting(ValidatedJSONModel):
    """
    The setting of a forecast that did best on the older pull requests.
    """

    method: str
    """
    The forecast it is for.
    """

    weights: ForecastWeights
    """
    How much each sign is believed.
    """

    highest_risk: float
    """
    The highest risk not warned of.
    """

    seats_kept: float
    """
    The share of the parallel work it kept there.
    """

    collisions_left: float
    """
    The share of the collisions it left there.
    """


def settings_tried() -> Iterator[ForecastWeights]:
    """
    :return: Every combination of weights tried.
    """
    for named, changed_with_named, similar, same_plan, often_changed in product(
        (0.3, 0.9), (0.0, 0.4), (0.3, 0.9), (0.0, 0.4), (0.0, 0.5, 1.0)
    ):
        yield ForecastWeights(
            named=named,
            changed_with_named=changed_with_named,
            similar=similar,
            same_plan=same_plan,
            often_changed=often_changed,
        )


def tune(
    *,
    forecast: Forecast,
    measurement: Measurement,
    counted: Callable[[Measurement, Method], ParallelWork],
) -> ChosenSetting:
    """
    :param forecast: The forecast to set.
    :param measurement: The older pull requests.
    :param counted: The way of counting parallel work the setting is chosen by.
    :return: The setting leaving the fewest collisions of those keeping enough work.
    """
    tried = []
    for weights in settings_tried():
        weighted = replace(forecast, weights=weights, risks={})
        risks = sorted(weighted.risk(pair=pair) for pair in measurement.period.pairs)
        for step in range(1, 20):
            highest_risk = risks[len(risks) * step // 20]
            work = counted(measurement, replace(weighted, highest_risk=highest_risk))
            if work.seats_kept >= LEAST_SEATS_KEPT:
                tried.append(
                    ChosenSetting(
                        method=forecast.name,
                        weights=weights,
                        highest_risk=highest_risk,
                        seats_kept=work.seats_kept,
                        collisions_left=work.collisions_left,
                    )
                )
    return min(
        tried, key=lambda setting: (setting.collisions_left, -setting.seats_kept)
    )


class Step(StrEnum):
    """
    What the script does.
    """

    TUNE = "tune"
    """
    Choose the settings on the older pull requests.
    """

    CHECK = "check"
    """
    Try the chosen settings on the pull requests they were chosen on.
    """

    TEST = "test"
    """
    Try the chosen settings on the newest ones.
    """


def write_json(*, path: Path, content: object) -> None:
    """
    :param path: The file to write.
    :param content: What to write as JSON.
    """
    TextFile(path=path).write(text=json.dumps(content, indent=1) + "\n")


if __name__ == "__main__":
    history = History.read(git=GitCommandRunner(working_directory=Path(sys.argv[1])))
    unset = ForecastWeights()
    forecasts = (
        Forecast(history=history, weights=unset, highest_risk=0.0),
        ForecastWithBranches(history=history, weights=unset, highest_risk=0.0),
    )
    if Step(sys.argv[2]) is Step.TUNE:
        older = Measurement(history.period(is_test=False), CollisionKind.TEXT_CONFLICT)
        chosen = [
            tune(forecast=forecast, measurement=older, counted=counted)
            for forecast, counted in zip(
                forecasts,
                (
                    lambda measurement, method: measurement.five_workers(method=method),
                    lambda measurement, method: measurement.one_at_a_time(
                        method=method
                    ),
                ),
                strict=True,
            )
        ]
        write_json(
            path=RecordedFile.SETTINGS,
            content=[setting.to_json() for setting in chosen],
        )
    settings = [
        ChosenSetting.from_json(data=data)
        for data in json.loads(TextFile(path=RecordedFile.SETTINGS).read())
    ]
    methods = (
        AllowEverything(),
        NeverSamePlan(history=history),
        NeverSamePackage(history=history),
        *(
            replace(
                forecast,
                weights=setting.weights,
                highest_risk=setting.highest_risk,
                risks={},
            )
            for forecast, setting in zip(forecasts, settings, strict=True)
        ),
    )
    is_test = Step(sys.argv[2]) is Step.TEST
    results = [
        Measurement(history.period(is_test=is_test), kind).result(method=method)
        for kind in CollisionKind
        for method in methods
    ]
    forecast_result = next(
        result for result in results if result.method == Forecast.name
    )
    blind = BlindResult.of(
        measurement=Measurement(
            history.period(is_test=is_test), CollisionKind.TEXT_CONFLICT
        ),
        warned_share=forecast_result.warned / forecast_result.pairs,
    )
    file_forecast = FileForecastResult.of(
        period=history.period(is_test=is_test),
        history=history,
        weights=settings[0].weights,
    )
    if is_test:
        write_json(
            path=RecordedFile.RESULTS,
            content={
                "methods": [result.to_json() for result in results],
                "blind_warnings": asdict(blind),
                "file_forecast": asdict(file_forecast),
            },
        )
    print(blind)
    print(file_forecast)
    for result in results:
        print(result.summary)
