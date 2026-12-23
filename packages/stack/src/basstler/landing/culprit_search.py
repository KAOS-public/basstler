"""
Finding the pull request a failing batch fails because of, by halving the batch.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.json_model import ValidatedJSONModel
from basstler.landing.batch import BatchMember, MergedBatch
from basstler.landing.check_step import CheckStep, StepResult

# %% the checkout the steps run in


@dataclass(frozen=True, kw_only=True)
class ScratchCheckout:
    """
    A clone that shares another repository's objects, which no one works in.
    """

    directory: Path
    """
    The clone's directory.
    """

    @classmethod
    def create(cls, *, source: GitCommandRunner, directory: Path) -> ScratchCheckout:
        """
        :param source: The repository whose commits are checked out.
        :param directory: An empty directory.
        :return: The checkout made there, with no commit checked out yet.
        """
        source.run(
            "clone",
            GitOption.QUIET,
            GitOption.SHARED,
            GitOption.NO_CHECKOUT,
            source.run(
                "rev-parse", GitOption.ABSOLUTE_PATHS, GitOption.COMMON_GIT_DIRECTORY
            ),
            directory.as_posix(),
        )
        return cls(directory=directory)

    def switch_to(self, *, commit: GitCommit) -> None:
        """
        Check *commit* out, keeping the files git ignores, such as environments.
        """
        GitCommandRunner(working_directory=self.directory).run(
            "checkout",
            GitOption.QUIET,
            GitOption.FORCE,
            GitOption.DETACH,
            commit.object_hash,
        )


# %% what the search found


class Probe(ValidatedJSONModel):
    """
    One run of the failed steps on the first pull requests of a batch.
    """

    member_count: int
    """
    How many pull requests were merged, none for the base alone.
    """

    steps: tuple[StepResult, ...]
    """
    How each of the steps ended.
    """

    @property
    def passed(self) -> bool:
        """
        Whether no step failed.
        """
        return all(step.passed for step in self.steps)


class SearchOutcome(StrEnum):
    """
    Why a batch failed.
    """

    CULPRIT_FOUND = "culprit-found"
    """
    It passes up to one pull request and fails with it.
    """

    BASE_FAILS = "base-fails"
    """
    The base fails without any pull request.
    """

    UNSTABLE = "unstable"
    """
    The failed steps passed when run again on the same commit.
    """


@dataclass(frozen=True, kw_only=True)
class SearchFinding:
    """
    What a search found.
    """

    outcome: SearchOutcome
    """
    Why the batch failed.
    """

    probes: tuple[Probe, ...]
    """
    The runs it took, in order.
    """

    culprit: BatchMember | None = None
    """
    The pull request the batch fails with; none for the other outcomes.
    """


# %% the search


@dataclass(kw_only=True)
class CulpritSearch:
    """
    A search through one failing batch, which runs only the steps that failed.
    """

    batch: MergedBatch
    """
    The batch that failed.
    """

    failed_steps: tuple[CheckStep, ...]
    """
    The steps that failed on it.
    """

    checkout: ScratchCheckout
    """
    Where the steps run.
    """

    probes: list[Probe] = field(default_factory=list)
    """
    The runs so far.
    """

    def find(self) -> SearchFinding:
        """
        :return: The first pull request the failed steps fail with, given those before
            it, unless they pass when run again or fail on the base already.
        """
        passing, failing = 0, len(self.batch.members)
        if self.passes_after(member_count=failing):
            return self.conclude(outcome=SearchOutcome.UNSTABLE)
        while failing - passing > 1:
            middle = (passing + failing) // 2
            if self.passes_after(member_count=middle):
                passing = middle
            else:
                failing = middle
        if passing == 0 and not self.passes_after(member_count=0):
            return self.conclude(outcome=SearchOutcome.BASE_FAILS)
        return self.conclude(
            outcome=SearchOutcome.CULPRIT_FOUND, culprit=self.batch.members[failing - 1]
        )

    def passes_after(self, *, member_count: int) -> bool:
        """
        :return: Whether the failed steps pass with only the first *member_count* pull
            requests; a step for something those do not have yet counts as passed.
        """
        self.checkout.switch_to(
            commit=self.batch.commit_after(member_count=member_count)
        )
        directory = self.checkout.directory
        probe = Probe(
            member_count=member_count,
            steps=tuple(
                step.run(checkout=directory)
                for step in self.failed_steps
                if step.applies_in(checkout=directory)
            ),
        )
        self.probes.append(probe)
        return probe.passed

    def conclude(
        self, *, outcome: SearchOutcome, culprit: BatchMember | None = None
    ) -> SearchFinding:
        """
        :return: The finding, with every run made.
        """
        return SearchFinding(
            outcome=outcome, culprit=culprit, probes=tuple(self.probes)
        )
