"""
Landing a checked batch, or refusing to, in a bare repository on this machine.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from basstler.git.command_options import GitOption
from basstler.git.commands import CommitLease, GitCommandRunner, ProposedPush
from basstler.git.remote import Remote
from basstler.landing.batch import BatchMerger
from basstler.landing.exceptions import (
    DestinationNotLocalError,
    LandingRefusedError,
    RefusalReason,
)
from basstler.landing.record import BatchVerdict, LandingRecord

# %% the landing


@dataclass(frozen=True, kw_only=True)
class RecordedLanding:
    """
    The landing of one recorded batch.
    """

    record: LandingRecord
    """
    What was checked.
    """

    destination: BatchMerger
    """
    The branch it lands on, in the bare repository holding it.
    """

    @classmethod
    def into_local_repository(
        cls, *, record: LandingRecord, git: GitCommandRunner, directory: Path
    ) -> RecordedLanding:
        """
        :param git: The clone the batch was merged in.
        :param directory: The bare repository to land in.
        :raises DestinationNotLocalError: If *directory* is no bare repository.
        """
        if not directory.is_dir():
            raise DestinationNotLocalError(destination=directory)
        bare = GitCommandRunner(working_directory=directory).attempt(
            "rev-parse", GitOption.IS_BARE_REPOSITORY
        )
        if bare.output != "true":
            raise DestinationNotLocalError(destination=directory)
        return cls(
            record=record,
            destination=BatchMerger(
                remote=Remote(git=git, location=directory.resolve().as_posix()),
                base_branch_name=record.base_branch_name,
            ),
        )

    def find_refusals(self) -> tuple[RefusalReason, ...]:
        """
        :return: Every reason not to land; none when what would land is what was checked.
        """
        record = self.record
        checks = {
            RefusalReason.NOT_PASSED: record.verdict is BatchVerdict.PASSED,
            RefusalReason.NO_STEP_PASSED: record.every_step_passed,
            RefusalReason.BASE_MOVED: self.destination.fetch_base() == record.base,
            RefusalReason.HEAD_MOVED: all(
                self.destination.fetch_head(
                    pull_request_number=head.pull_request_number
                )
                == head
                for head in record.landed
            ),
            RefusalReason.TREE_DIFFERS: self.merges_to_the_checked_tree(),
        }
        return tuple(reason for reason, holds in checks.items() if not holds)

    def merges_to_the_checked_tree(self) -> bool:
        """
        :return: Whether merging the recorded heads onto the recorded base again gives
            the tree that was checked, and the commit to land holds it.
        """
        git = self.destination.remote.git
        merged = self.destination.merge(base=self.record.base, heads=self.record.landed)
        return {
            git.tree_of(commit=merged.result.object_hash),
            git.tree_of(commit=self.record.result.object_hash),
        } == {self.record.result_tree}

    @property
    def push(self) -> ProposedPush:
        """
        The one push that lands the batch, refused if the base moves meanwhile.
        """
        base_reference = f"refs/heads/{self.record.base_branch_name}"
        return ProposedPush(
            remote=self.destination.remote.location,
            refspec=f"{self.record.result.object_hash}:{base_reference}",
            lease=CommitLease(reference=base_reference, commit=self.record.base),
        )

    def land(self) -> None:
        """
        Put the base branch at the checked commit.

        :raises LandingRefusedError: If anything differs from what was checked.
        :raises GitCommandFailed: If the push is refused, such as when the base moved
            after it was read.
        """
        refusals = self.find_refusals()
        if refusals:
            raise LandingRefusedError(reasons=refusals)
        self.destination.remote.git.push(proposed=self.push).raise_if_failed()

    def describe_on_github(self, *, repository_url: str) -> str:
        """
        :param repository_url: The repository the pull requests are open in.
        :return: What landing the batch there would run, which nothing here does.
        """
        lease = CommitLease(
            reference=f"refs/heads/{self.record.base_branch_name}",
            commit=self.record.base,
        )
        return (
            f"git push {lease.option} {repository_url} {self.push.refspec}\n"
            f"GitHub would then show {len(self.record.landed)} pull requests as merged, "
            f"as {self.record.base_branch_name} holds their heads, and run its tests "
            "once."
        )
