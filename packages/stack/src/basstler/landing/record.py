"""
What a check of a batch established, kept so that landing can refuse anything else.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from basstler.git.commit import GitCommit
from basstler.json_model import ValidatedJSONModel
from basstler.landing.batch import ConflictingHead, PullRequestHead
from basstler.landing.check_step import StepResult
from basstler.landing.culprit_search import Probe
from basstler.text_file import TextFile

# %% the verdict


class BatchVerdict(StrEnum):
    """
    Whether a batch may land, and why not.
    """

    PASSED = "passed"
    """
    Every step passed on the merged batch.
    """

    NOTHING_TO_LAND = "nothing-to-land"
    """
    Every pull request conflicts or was dropped.
    """

    NO_STEP_RAN = "no-step-ran"
    """
    No step was found to run, which proves nothing.
    """

    BASE_FAILS = "base-fails"
    """
    The steps fail on the base already, so no pull request is to blame.
    """

    UNSTABLE = "unstable"
    """
    Steps that failed passed when run again on the same commit.
    """


# %% the record


class DroppedPullRequest(ValidatedJSONModel):
    """
    A pull request dropped from a batch because it fails with it.
    """

    head: PullRequestHead
    """
    The head dropped.
    """

    merged_before: tuple[int, ...]
    """
    The numbers of the pull requests it was merged after when it failed.
    """

    failed_steps: tuple[StepResult, ...]
    """
    The steps that failed on the batch holding it.
    """

    probes: tuple[Probe, ...]
    """
    The runs that found it.
    """


class LandingRecord(ValidatedJSONModel):
    """
    One checked batch.
    """

    base_branch_name: str
    """
    The branch it is landed on.
    """

    base: GitCommit
    """
    The commit it was merged onto.
    """

    result: GitCommit
    """
    The commit holding every pull request landed.
    """

    result_tree: str
    """
    The hash of the tree the steps ran on.
    """

    verdict: BatchVerdict
    """
    Whether it may land.
    """

    steps: tuple[StepResult, ...]
    """
    How each step ended on the last merged batch.
    """

    landed: tuple[PullRequestHead, ...]
    """
    The pull requests of the last merged batch, in order.
    """

    dropped: tuple[DroppedPullRequest, ...] = ()
    """
    The pull requests found to break the batch.
    """

    conflicting: tuple[ConflictingHead, ...] = ()
    """
    The pull requests git cannot merge.
    """

    unexplained_probes: tuple[Probe, ...] = ()
    """
    The runs of a search that ended without a culprit.
    """

    @property
    def every_step_passed(self) -> bool:
        """
        Whether at least one step ran and none failed.
        """
        return bool(self.steps) and all(step.passed for step in self.steps)

    @classmethod
    def read(cls, *, path: Path) -> LandingRecord:
        """
        :return: The record kept at *path*.
        """
        return cls.from_json(data=json.loads(TextFile(path=path).read()))

    def write(self, *, path: Path) -> None:
        """
        Keep the record at *path*.
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=path).write(text=json.dumps(self.to_json(), indent=1) + "\n")


# %% the record in words


@dataclass(frozen=True, kw_only=True)
class RecordReport:
    """
    A record written for a person.
    """

    record: LandingRecord
    """
    The record.
    """

    @property
    def text(self) -> str:
        """
        The verdict, then what became of every pull request and every step.
        """
        record = self.record
        return "\n".join(
            (
                f"{record.verdict}: {self.name_pull_requests(heads=record.landed)} "
                f"on {record.base_branch_name} at {record.base.object_hash}",
                f"  merged as {record.result.object_hash}, tree {record.result_tree}",
                *(
                    f"  step {step.step}: exit {step.exit_status} "
                    f"after {step.seconds:g} s"
                    for step in record.steps
                ),
                *(
                    f"  dropped #{dropped.head.pull_request_number}: "
                    f"{', '.join(step.step for step in dropped.failed_steps)} fails "
                    f"with it on top of {self.name_numbers(numbers=dropped.merged_before)}"
                    f", found in {len(dropped.probes)} further runs"
                    for dropped in record.dropped
                ),
                *(
                    f"  left out #{conflict.head.pull_request_number}: conflicts in "
                    f"{', '.join(map(str, conflict.conflicted_paths))}"
                    for conflict in record.conflicting
                ),
            )
        )

    @classmethod
    def name_pull_requests(cls, *, heads: tuple[PullRequestHead, ...]) -> str:
        """
        :return: The pull requests, by number.
        """
        return cls.name_numbers(
            numbers=tuple(head.pull_request_number for head in heads)
        )

    @staticmethod
    def name_numbers(*, numbers: tuple[int, ...]) -> str:
        """
        :return: The numbers as GitHub writes them.
        """
        return ", ".join(f"#{number}" for number in numbers) or "the base alone"
