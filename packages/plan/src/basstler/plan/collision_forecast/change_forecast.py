"""
Which files planned work will probably change, and how probably two pieces of work
collide.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import PurePosixPath

from basstler.git.commands import GitCommandRunner
from basstler.plan.collision_forecast.landed_changes import LandedChanges
from basstler.plan.collision_forecast.repository_files import RepositoryFiles
from basstler.plan.collision_forecast.wording import Wording

CERTAIN = 1 - 1e-9
"""
The highest likelihood calculated with, just short of one so its logarithm exists.
"""

# %% inputs


@dataclass(frozen=True, kw_only=True)
class WorkDescription:
    """
    What is written about a piece of work before it starts.
    """

    label: str
    """
    How the work is named to the reader.
    """

    plan_identifier: str
    """
    The plan it belongs to.
    """

    text: str
    """
    Its title and its notes.
    """


@dataclass(frozen=True, kw_only=True)
class ForecastWeights:
    """
    How much each sign that work will change a file is believed, from zero to one; as
    given, what did best on basstler's older pull requests.
    """

    named: float = 0.9
    """
    The description names the file, or a class, function, command or directory of it.
    """

    changed_with_named: float = 0.4
    """
    Earlier changes that touched a file the description names touched this one too.
    """

    similar: float = 0.9
    """
    Earlier changes described in similar words touched it.
    """

    same_plan: float = 0.0
    """
    Earlier changes of the same plan touched it.
    """

    often_changed: float = 0.0
    """
    Recent changes touched it, whatever they were about.
    """


# %% one forecast


@dataclass(frozen=True, kw_only=True)
class ChangeForecast:
    """
    How likely a piece of work changes each file.
    """

    work: WorkDescription
    """
    The work.
    """

    likelihoods: Mapping[PurePosixPath, float]
    """
    How likely it changes each file, without the files nothing points to.
    """

    def moved_into(self, *, files: RepositoryFiles) -> ChangeForecast:
        """
        :param files: The files of a later commit.
        :return: This forecast with each file as it is called there, without those gone.
        """
        likelihoods: dict[PurePosixPath, float] = {}
        for path, likelihood in self.likelihoods.items():
            present = files.moved_to(path=path)
            if present is not None:
                likelihoods[present] = max(likelihoods.get(present, 0.0), likelihood)
        return replace(self, likelihoods=likelihoods)

    def with_changed(self, *, paths: Iterable[PurePosixPath]) -> ChangeForecast:
        """
        :param paths: The files the work has changed already.
        :return: This forecast with those files certain.
        """
        return replace(
            self, likelihoods={**self.likelihoods, **dict.fromkeys(paths, 1.0)}
        )

    def collision_risk(self, *, other: ChangeForecast) -> float:
        """
        :param other: The forecast of work that would run beside this one.
        :return: How likely the two change at least one file in common, taking the files
            as independent of each other.

        .. note:: Good for comparing pairs only. Files are not independent, so far
            fewer pairs of a high risk collide than the number says.
        """
        return 1 - math.exp(
            sum(
                math.log1p(-min(likelihood * other.likelihoods[path], CERTAIN))
                for path, likelihood in self.likelihoods.items()
                if path in other.likelihoods
            )
        )

    def likeliest_shared_paths(
        self, *, other: ChangeForecast, count: int
    ) -> tuple[PurePosixPath, ...]:
        """
        :param other: The forecast of work that would run beside this one.
        :param count: How many files to name at most.
        :return: The files both will most likely change, likeliest first.
        """
        shared = self.likelihoods.keys() & other.likelihoods.keys()
        return tuple(
            sorted(
                shared,
                key=lambda path: (
                    -self.likelihoods[path] * other.likelihoods[path],
                    path,
                ),
            )[:count]
        )


# %% the signs a forecast is made of


@dataclass(frozen=True, kw_only=True)
class ChangeSigns:
    """
    What points to each file a piece of work may change, sign by sign, each from zero to
    one.
    """

    work: WorkDescription
    """
    The work.
    """

    named: Mapping[PurePosixPath, float]
    """
    The files its description names, each counting less the more files one name stands
    for.
    """

    changed_with_named: Mapping[PurePosixPath, float]
    """
    The share of the changes touching the :attr:`named` files that touched each file.
    """

    similar: Mapping[PurePosixPath, float]
    """
    The share of the earlier changes most like the description that touched each file.
    """

    same_plan: Mapping[PurePosixPath, float]
    """
    The share of its plan's earlier changes that touched each file.
    """

    often_changed: Mapping[PurePosixPath, float]
    """
    The share of the newest changes that touched each file.
    """

    def forecast(self, *, weights: ForecastWeights) -> ChangeForecast:
        """
        :param weights: How much each sign is believed.
        :return: How likely the work changes each file, taking the signs as independent
            of each other.
        """
        unlikelihoods: defaultdict[PurePosixPath, float] = defaultdict(lambda: 1.0)
        for weight, shares in (
            (weights.named, self.named),
            (weights.changed_with_named, self.changed_with_named),
            (weights.similar, self.similar),
            (weights.same_plan, self.same_plan),
            (weights.often_changed, self.often_changed),
        ):
            for path, share in shares.items():
                unlikelihoods[path] *= 1 - weight * share
        return ChangeForecast(
            work=self.work,
            likelihoods={
                path: 1 - unlikelihood for path, unlikelihood in unlikelihoods.items()
            },
        )


# %% forecasting


@dataclass(frozen=True, kw_only=True)
class ChangeForecaster:
    """
    Forecasts from one state of the repository and of its plans.
    """

    files: RepositoryFiles
    """
    The files of the main branch.
    """

    landed: LandedChanges
    """
    What the main branch took in so far.
    """

    weights: ForecastWeights = ForecastWeights()
    """
    How much each sign is believed.
    """

    similar_change_count: int = 10
    """
    How many of the most similar earlier changes are asked.
    """

    recent_change_count: int = 50
    """
    How many of the newest changes tell which files are changed often.
    """

    @classmethod
    def at(
        cls, *, main_commit: str, notes_commit: str, git: GitCommandRunner
    ) -> ChangeForecaster:
        """
        :param main_commit: The commit of the main branch the work starts from.
        :param notes_commit: The commit of the personal-notes branch holding the plans.
        :param git: The repository holding both.
        :return: A forecaster that knows nothing later than the two commits.
        """
        files = RepositoryFiles.at(commit=main_commit, git=git)
        return cls(
            files=files,
            landed=LandedChanges.before(
                commit=main_commit,
                files=files,
                plans_by_branch=LandedChanges.plans_by_branch(
                    notes_commit=notes_commit, git=git
                ),
                git=git,
            ),
        )

    def forecast(self, *, work: WorkDescription) -> ChangeForecast:
        """
        :param work: Work that has not started.
        :return: How likely it changes each file.
        """
        return self.signs(work=work).forecast(weights=self.weights)

    def signs(self, *, work: WorkDescription) -> ChangeSigns:
        """
        :param work: Work that has not started.
        :return: What points to each file it may change.
        """
        named = self.named_paths(wording=Wording(text=work.text))
        return ChangeSigns(
            work=work,
            named=named,
            changed_with_named=self.changed_with(paths=named),
            similar=self.changed_by_similar(text=work.text),
            same_plan=self.changed_by_plan(work=work),
            often_changed=self.often_changed,
        )

    def named_paths(self, *, wording: Wording) -> dict[PurePosixPath, float]:
        """
        :param wording: The description.
        :return: The files it names, each counting less the more files one name stands
            for.
        """
        shares: dict[PurePosixPath, float] = {}
        for name in sorted(wording.code_names):
            paths = self.files.named_by(name=name)
            for path in paths:
                shares[path] = max(shares.get(path, 0.0), 1 / len(paths))
        return shares

    def changed_with(
        self, *, paths: Mapping[PurePosixPath, float]
    ) -> dict[PurePosixPath, float]:
        """
        :param paths: The files the description names, and how clearly.
        :return: The share of the changes touching those that touched each file.
        """
        weights = {
            position: max(paths[path] for path in change.paths & paths.keys())
            for position, change in enumerate(self.landed.changes)
            if change.paths & paths.keys()
        }
        return self.landed.share_changing_each_file(changes=weights)

    def changed_by_similar(self, *, text: str) -> dict[PurePosixPath, float]:
        """
        :param text: The description.
        :return: The share of the earlier changes most like it that touched each file.
        """
        similarities = Counter(
            dict(enumerate(self.landed.rarity.similarities(wording=Wording(text=text))))
        )
        return self.landed.share_changing_each_file(
            changes={
                position: similarity
                for position, similarity in similarities.most_common(
                    self.similar_change_count
                )
                if similarity
            }
        )

    def changed_by_plan(self, *, work: WorkDescription) -> dict[PurePosixPath, float]:
        """
        :param work: The work.
        :return: The share of its plan's earlier changes that touched each file.
        """
        return self.landed.share_changing_each_file(
            changes={
                position: 1.0
                for position, change in enumerate(self.landed.changes)
                if change.plan_identifier == work.plan_identifier
            }
        )

    @cached_property
    def often_changed(self) -> dict[PurePosixPath, float]:
        """
        The share of the newest changes that touched each file.
        """
        newest = range(min(self.recent_change_count, len(self.landed.changes)))
        return self.landed.share_changing_each_file(changes=dict.fromkeys(newest, 1.0))
