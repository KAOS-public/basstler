"""
Checking a batch of pull requests once, dropping each one that breaks it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from basstler.git.commit import GitCommit
from basstler.landing.batch import (
    BatchMerger,
    MergedBatch,
)
from basstler.landing.check_step import CheckStep, StepChoice, StepResult
from basstler.landing.culprit_search import (
    CulpritSearch,
    Probe,
    ScratchCheckout,
    SearchFinding,
    SearchOutcome,
)
from basstler.landing.record import BatchVerdict, DroppedPullRequest, LandingRecord

# %% the check


@dataclass(frozen=True, kw_only=True)
class CheckedBatch:
    """
    A merged batch and how each of its steps ended.
    """

    batch: MergedBatch
    """
    The batch.
    """

    results: tuple[tuple[CheckStep, StepResult], ...]
    """
    Every step, with how it ended.
    """

    @property
    def failed(self) -> tuple[tuple[CheckStep, StepResult], ...]:
        """
        The steps that failed.
        """
        return tuple(
            (step, result) for step, result in self.results if not result.passed
        )


@dataclass(frozen=True, kw_only=True)
class BatchCheck:
    """
    A check of several pull requests as one batch.
    """

    merger: BatchMerger
    """
    What reads and merges them.
    """

    step_choice: StepChoice
    """
    What decides the steps they are checked with.
    """

    checkout: ScratchCheckout
    """
    Where the steps run.
    """

    def run(self, *, pull_request_numbers: Sequence[int]) -> LandingRecord:
        """
        Merge the pull requests in the order given, run the steps on the result, and
        drop the culprit and check the rest again for as long as they fail.

        :return: What may land, and what became of the others.
        """
        base = self.merger.fetch_base()
        waiting = [
            self.merger.fetch_head(pull_request_number=number)
            for number in pull_request_numbers
        ]
        dropped: list[DroppedPullRequest] = []
        while True:
            batch = self.merger.merge(base=base, heads=waiting)
            if not batch.members:
                return self.record(
                    checked=CheckedBatch(batch=batch, results=()),
                    verdict=BatchVerdict.NOTHING_TO_LAND,
                    dropped=dropped,
                )
            checked = self.check(batch=batch)
            if not checked.results:
                return self.record(
                    checked=checked, verdict=BatchVerdict.NO_STEP_RAN, dropped=dropped
                )
            if not checked.failed:
                return self.record(
                    checked=checked, verdict=BatchVerdict.PASSED, dropped=dropped
                )
            finding = CulpritSearch(
                batch=batch,
                failed_steps=tuple(step for step, _ in checked.failed),
                checkout=self.checkout,
            ).find()
            if finding.outcome is not SearchOutcome.CULPRIT_FOUND:
                return self.record(
                    checked=checked,
                    verdict=BatchVerdict(finding.outcome),
                    dropped=dropped,
                    unexplained_probes=finding.probes,
                )
            dropped.append(self.drop_culprit(batch=batch, finding=finding))
            waiting.remove(finding.culprit.head)

    def check(self, *, batch: MergedBatch) -> CheckedBatch:
        """
        :return: The batch, with every step it needs run on its result.
        """
        self.checkout.switch_to(commit=batch.result)
        directory = self.checkout.directory
        return CheckedBatch(
            batch=batch,
            results=tuple(
                (step, step.run(checkout=directory))
                for step in self.step_choice.steps_for(
                    checkout=directory, base=batch.base
                )
            ),
        )

    @staticmethod
    def drop_culprit(
        *, batch: MergedBatch, finding: SearchFinding
    ) -> DroppedPullRequest:
        """
        :return: The culprit found in *batch*, with what shows it.
        """
        position = batch.members.index(finding.culprit)
        first_failing_probe = next(
            probe for probe in finding.probes if probe.member_count == position + 1
        )
        return DroppedPullRequest(
            head=finding.culprit.head,
            merged_before=tuple(
                member.head.pull_request_number for member in batch.members[:position]
            ),
            failed_steps=tuple(
                result for result in first_failing_probe.steps if not result.passed
            ),
            probes=finding.probes,
        )

    def record(
        self,
        *,
        checked: CheckedBatch,
        verdict: BatchVerdict,
        dropped: list[DroppedPullRequest],
        unexplained_probes: tuple[Probe, ...] = (),
    ) -> LandingRecord:
        """
        :return: The record of the last batch checked.
        """
        batch = checked.batch
        return LandingRecord(
            base_branch_name=self.merger.base_branch_name,
            base=batch.base,
            result=GitCommit(object_hash=batch.result.object_hash),
            result_tree=self.merger.remote.git.tree_of(commit=batch.result.object_hash),
            verdict=verdict,
            steps=tuple(result for _, result in checked.results),
            landed=tuple(member.head for member in batch.members),
            dropped=tuple(dropped),
            conflicting=batch.conflicting,
            unexplained_probes=unexplained_probes,
        )
