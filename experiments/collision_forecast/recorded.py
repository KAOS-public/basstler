"""
What the experiment records of the repository's history, as the files in ``data`` hold
it.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from basstler.git.commands import GitCommandRunner
from basstler.json_model import ValidatedJSONModel
from basstler.locations import PathEnumeration, ProjectLocation
from basstler.plan.model import PlanDocument, PlanManifest

# %% files


class RecordedFile(PathEnumeration):
    """
    The files the experiment keeps beside its scripts.
    """

    PULL_REQUESTS = Path(__file__).parent / "data" / "pull_requests.tsv"
    """
    Every pull request of the repository, as GitHub listed them.
    """

    HISTORY = Path(__file__).parent / "data" / "history.json"
    """
    What :class:`RecordedHistory` holds.
    """

    SETTINGS = Path(__file__).parent / "data" / "settings.json"
    """
    How well each setting tried did on the older pull requests.
    """

    RESULTS = Path(__file__).parent / "data" / "results.json"
    """
    What each method reached on the newest pull requests.
    """

    FINDINGS = Path(__file__).parent / "data" / "findings.json"
    """
    What the collisions come from.
    """

    TRIAL = Path(__file__).parent / "data" / "trial.json"
    """
    What the workers of the trial on a scratch repository reached.
    """


# %% records


class ItemBeforeStart(ValidatedJSONModel):
    """
    Where a plan item stands as written before its pull request's first own commit.
    """

    notes_commit: str
    """
    The commit of the notes branch it was read at.
    """

    plan_identifier: str
    """
    The plan it belongs to.
    """

    item_identifier: str
    """
    Its id within the plan.
    """

    def text(self, *, git: GitCommandRunner) -> str:
        """
        :param git: A clone holding the notes branch.
        :return: Its title and notes, which are read there and never recorded here.
        """
        manifest = ProjectLocation.PLANS / self.plan_identifier / PlanDocument.MANIFEST
        plan = PlanManifest.from_yaml(
            text=git.run("show", f"{self.notes_commit}:{manifest.as_posix()}")
        )
        item = next(
            item for item in plan.items if item.identifier == self.item_identifier
        )
        return f"{item.content['title']}\n{item.notes}"


class DatedChange(ValidatedJSONModel):
    """
    What one pull request's own commits written at one moment change.
    """

    written_at: datetime
    """
    When the commits were written.
    """

    paths: tuple[str, ...]
    """
    The files they change.
    """


class ForecastPullRequest(ValidatedJSONModel):
    """
    A pull request whose item existed before it, with what it went on to change.
    """

    number: int
    """
    Its number.
    """

    item: ItemBeforeStart
    """
    The only description a forecast may read.
    """

    main_commit: str
    """
    The last commit of the main branch before the work started.
    """

    start: datetime
    """
    When its first own commit was written, or it was opened if that is earlier.
    """

    end: datetime
    """
    When it was merged or closed, or the history was recorded while it is open.
    """

    changed_paths: tuple[str, ...]
    """
    The files its own commits change in the end.
    """

    dated_changes: tuple[DatedChange, ...]
    """
    What its own commits changed when, oldest first.
    """

    def paths_changed_before(self, *, moment: datetime) -> set[str]:
        """
        :param moment: When other work started.
        :return: The files its commits written until then change.
        """
        return {
            path
            for change in self.dated_changes
            if change.written_at < moment
            for path in change.paths
        }


class ConcurrentPair(ValidatedJSONModel):
    """
    Two pull requests worked on at the same time, neither built on the other.
    """

    earlier_number: int
    """
    The one that started first.
    """

    later_number: int
    """
    The one that started while the first was running.
    """

    has_text_conflict: bool | None
    """
    Whether git could not merge the two; ``None`` when history no longer shows it.
    """

    conflicting_paths: tuple[str, ...]
    """
    The files both changed that git could not merge.
    """

    paths_conflicting_by_the_pair_alone: tuple[str, ...]
    """
    Those of :attr:`conflicting_paths` in which neither head conflicts with what the
    other was built on, so nothing but the two pull requests is the cause.
    """

    shared_definitions: tuple[str, ...]
    """
    The functions, methods and class bodies both changed, as ``path::name``.
    """


class RecordedHistory(ValidatedJSONModel):
    """
    The pull requests a forecast can be tried on, and which of them collided.
    """

    pull_request_count: int
    """
    How many pull requests the repository has.
    """

    without_earlier_item: tuple[int, ...]
    """
    The pull requests no item described before they started.
    """

    pull_requests: tuple[ForecastPullRequest, ...]
    """
    The pull requests an item described before they started, by start.
    """

    stacked_pair_count: int
    """
    How many overlapping pairs were left out because one is built on the other.
    """

    same_item_pair_count: int
    """
    How many overlapping pairs were left out because both are for one item.
    """

    pairs: tuple[ConcurrentPair, ...]
    """
    The pairs worked on at the same time.
    """
